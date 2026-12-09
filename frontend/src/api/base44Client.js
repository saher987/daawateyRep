// Compatibility shim: the ported pages/components (from
// github.com/saher987/zaffaf) call a uniform `base44.entities.X` /
// `base44.auth.Y` / `base44.functions.invoke(name, payload)` client — that
// was Base44's platform SDK. This module gives them the same call surface
// backed by *this* app's REST API instead, so pages port with little to no
// changes to their own code.
//
// This is NOT a generic re-implementation of Base44's entity filter/RLS
// engine — each method below maps the *specific* call shapes the ported
// pages actually use onto this backend's specific endpoints (documented
// inline). If a future ported page calls an entity method in a new shape,
// it needs a matching case added here (and usually a matching backend
// endpoint first) — see BUSINESS_LOGIC.md.

import { Capacitor } from '@capacitor/core'
import { auth as firebaseAuth } from '@/lib/firebase'
import { signOut } from 'firebase/auth'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

async function request(path, { method = 'GET', body, auth = true, params } = {}) {
  const headers = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'

  if (auth) {
    const token = await firebaseAuth.currentUser?.getIdToken()
    if (token) headers.Authorization = `Bearer ${token}`
    // web / android / ios, recorded on the audit log (backend app/audit.py).
    // Signed-in requests only: they're preflighted for Authorization
    // anyway, whereas on the public pages a custom header would add a CORS
    // preflight that isn't there today.
    headers['X-Client-Platform'] = Capacitor.getPlatform()
  }

  let url = `${API_BASE_URL}${path}`
  if (params) {
    const qs = new URLSearchParams()
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null) qs.set(key, value)
    }
    const qsString = qs.toString()
    if (qsString) url += `?${qsString}`
  }

  const res = await fetch(url, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })

  if (!res.ok) {
    let detail
    try {
      detail = (await res.json()).detail
    } catch {
      /* body wasn't JSON — fall through to the generic message below */
    }
    throw new ApiError(detail || `${method} ${path} failed: ${res.status}`, res.status)
  }
  if (res.status === 204) return null
  return res.json()
}

// --- auth --------------------------------------------------------------

function toBase44User(me) {
  if (!me) return null
  const full_name = [me.nickname, me.first_name, me.last_name].filter(Boolean).join(' ') || me.email
  return { ...me, full_name }
}

const authApi = {
  async me() {
    return toBase44User(await request('/api/me'))
  },

  async updateMe(data) {
    return toBase44User(await request('/api/profile', { method: 'PUT', body: data }))
  },

  async isAuthenticated() {
    await firebaseAuth.authStateReady()
    return !!firebaseAuth.currentUser
  },

  async logout(redirectTo) {
    await signOut(firebaseAuth)
    if (typeof redirectTo === 'string') {
      window.location.href = redirectTo
    }
  },

  redirectToLogin(_returnUrl) {
    // The original built a same-origin-validated returnTo redirect
    // (authReturnTo.js) around Base44's own OAuth redirect flow — not
    // ported, since Firebase's sign-in doesn't work that way (native:
    // system picker, web: popup). Landing on /login is enough; there's no
    // return-to-previous-page behavior yet.
    window.location.href = '/login'
  },
}

// --- entities ------------------------------------------------------------

const eventsApi = {
  async list() {
    return request('/api/events')
  },
  async filter(query) {
    if ('id' in query) {
      const event = await request(`/api/events/${query.id}`)
      return [event]
    }
    if ('owner_phones' in query) {
      // MyEvent.jsx's "events I own" query — /api/my-events already does
      // the owner_phones/manager_phones matching server-side.
      return request('/api/my-events')
    }
    if (
      'status' in query &&
      query.status &&
      typeof query.status === 'object' &&
      '$in' in query.status
    ) {
      // VenueSchedule.jsx / MyVenueDetail.jsx's "every active/draft event"
      // query, always followed by the caller's own venue-ownership filter —
      // /api/venue-events already applies that scoping server-side (see
      // its docstring), so it covers this shape regardless of exactly which
      // statuses were asked for.
      return request('/api/venue-events')
    }
    console.warn('base44Client shim: unhandled Event.filter() query', query)
    return []
  },
  async create(data) {
    return request('/api/events', { method: 'POST', body: data })
  },
  async update(id, data) {
    if (Object.keys(data).length === 1 && data.status === 'active') {
      // EventDetails.jsx's "Activate event" button, ported unchanged from
      // the original: Event.update(id, {status: "active"}) — which worked
      // there because Base44's generic entity update accepted any field.
      // Our PUT /api/events/{id} deliberately excludes `status` (see
      // schemas.EventUpdate): draft->active is a validated transition
      // with its own endpoint, not an arbitrary overwrite. Without this
      // special case the PUT silently no-ops (extra fields are just
      // dropped, not rejected) — the button looked broken with no error
      // anywhere.
      return request(`/api/events/${id}/activate`, { method: 'POST' })
    }
    return request(`/api/events/${id}`, { method: 'PUT', body: data })
  },
  async delete(id) {
    return request(`/api/events/${id}`, { method: 'DELETE' })
  },
}

const invitationRecipientsApi = {
  async list(_sort, limit) {
    // Cross-event (Invitees.jsx / Dashboard.jsx) — distinct from filter()
    // below, which is always "my own invitations".
    return request('/api/recipients', { params: { limit } })
  },
  async filter(query) {
    // Every current call site queries the *signed-in user's own*
    // invitations (by their own phone/email/user_id) — /api/my-invitations
    // already does that OR-match server-side, so the specific key in
    // `query` doesn't change which endpoint to call, just confirms intent.
    if ('phone' in query || 'email' in query || 'user_id' in query) {
      const mine = await request('/api/my-invitations')
      return mine.map((entry) => entry.recipient)
    }
    console.warn('base44Client shim: unhandled InvitationRecipient.filter() query', query)
    return []
  },
  async update(_id, _data) {
    // The only call sites for this were redundant client-side "mark as
    // opened" bookkeeping — already handled server-side by
    // GET /api/invitations/{token} (and reflected back through
    // /api/my-invitations), so this is a deliberate no-op rather than a
    // missing feature. See BUSINESS_LOGIC.md.
    return null
  },
  async delete(id) {
    // InviteeRow.jsx's per-invitee delete button. Previously had no
    // mapping at all here, so the call TypeError'd — silently, since it
    // wasn't awaited-and-caught anywhere obvious.
    return request(`/api/invitation-recipients/${id}`, { method: 'DELETE' })
  },
  subscribe(_callback) {
    // Base44's realtime entity subscriptions have no equivalent here yet —
    // pages relying on this for live updates fall back to their own
    // polling/refetch-after-mutation, which is what actually drives their
    // UI already. Returns a no-op unsubscribe, matching the real API shape.
    return () => {}
  },
}

const venuesApi = {
  async list() {
    return request('/api/venues')
  },
  async get(id) {
    return request(`/api/venues/${id}`)
  },
  async create(data) {
    return request('/api/venues', { method: 'POST', body: data })
  },
  async update(id, data) {
    return request(`/api/venues/${id}`, { method: 'PUT', body: data })
  },
  async delete(id) {
    return request(`/api/venues/${id}`, { method: 'DELETE' })
  },
}

// Event professionals directory. The browse calls are public (auth:
// false) — provider pages are shareable links anyone can open; my* calls
// are any signed-in user's own listings; manage* calls are admin/manager
// only (see backend app/routers/providers.py).
const providersApi = {
  async listCategories() {
    return request('/api/provider-categories', { auth: false })
  },
  async list(params) {
    return request('/api/providers', { auth: false, params })
  },
  async get(id) {
    return request(`/api/providers/${id}`, { auth: false })
  },
  // Fire-and-forget from the contact buttons — a failed count must never
  // block the call/WhatsApp link itself.
  recordContactClick(id, kind) {
    request(`/api/providers/${id}/contact-clicks`, { method: 'POST', auth: false, body: { kind } }).catch(() => {})
  },
  async manageList() {
    return request('/api/manage/providers')
  },
  async manageCreate(data) {
    return request('/api/manage/providers', { method: 'POST', body: data })
  },
  async manageUpdate(id, data) {
    return request(`/api/manage/providers/${id}`, { method: 'PUT', body: data })
  },
  async manageDelete(id) {
    return request(`/api/manage/providers/${id}`, { method: 'DELETE' })
  },
  async manageReview(id, action, note) {
    return request(`/api/manage/providers/${id}/review`, { method: 'POST', body: { action, note } })
  },
  // Self-listing: the signed-in user's own businesses ("List your business").
  async myList() {
    return request('/api/my-providers')
  },
  async mySubmit(data) {
    return request('/api/my-providers', { method: 'POST', body: data })
  },
  async myUpdate(id, data) {
    return request(`/api/my-providers/${id}`, { method: 'PUT', body: data })
  },
  async myDelete(id) {
    return request(`/api/my-providers/${id}`, { method: 'DELETE' })
  },
  async manageListCategories() {
    return request('/api/manage/provider-categories')
  },
  async manageCreateCategory(data) {
    return request('/api/manage/provider-categories', { method: 'POST', body: data })
  },
  async manageUpdateCategory(id, data) {
    return request(`/api/manage/provider-categories/${id}`, { method: 'PUT', body: data })
  },
  async manageDeleteCategory(id) {
    return request(`/api/manage/provider-categories/${id}`, { method: 'DELETE' })
  },
  async manageReorderCategories(ids) {
    return request('/api/manage/provider-categories/order', { method: 'PUT', body: { ids } })
  },
}

const usersApi = {
  async filter(query) {
    const params = {}
    if (query.phone) params.phone = query.phone
    if (query.email) params.email = query.email
    if (query.name) params.name = query.name
    return request('/api/users', { params })
  },
  async list(_sort, limit) {
    return request('/api/users', { params: { limit } })
  },
  async update(id, data) {
    return request(`/api/users/${id}`, { method: 'PUT', body: data })
  },
  // Admin "delete" action — soft: deactivates the account (blocks sign-in,
  // keeps their events/invitations/RSVPs intact for the real guests
  // attached to them) rather than erasing the row. See backend/app/
  // routers/users.py's deactivate_user docstring for why.
  async delete(id) {
    return request(`/api/users/${id}`, { method: 'DELETE' })
  },
  async reactivate(id) {
    return request(`/api/users/${id}/reactivate`, { method: 'POST' })
  },
}

// A separate namespace from `entities.User`, matching Base44's own split —
// inviteUser is an account-provisioning action, not an entity CRUD call.
const usersNamespaceApi = {
  async inviteUser(email, role, phone) {
    return request('/api/invites', { method: 'POST', body: { email, role, phone } })
  },
  // People from earlier guest lists (not registered), for AddInviteeDialog.
  async inviteeSuggestions(q) {
    return request(`/api/invitee-suggestions?q=${encodeURIComponent(q)}`)
  },
}

const eventRequestsApi = {
  async list() {
    return request('/api/event-requests')
  },
  async create(data) {
    return request('/api/event-requests', { method: 'POST', body: data })
  },
  async update(id, data) {
    return request(`/api/event-requests/${id}`, { method: 'PUT', body: data })
  },
}

const plannedWeddingsApi = {
  async list() {
    return request('/api/planned-weddings')
  },
  async create(data) {
    return request('/api/planned-weddings', { method: 'POST', body: data })
  },
  async update(id, data) {
    return request(`/api/planned-weddings/${id}`, { method: 'PUT', body: data })
  },
  async delete(id) {
    return request(`/api/planned-weddings/${id}`, { method: 'DELETE' })
  },
}

const notificationsApi = {
  async filter(query) {
    return request('/api/notifications', {
      params: { unread_only: query?.is_read === false ? true : undefined },
    })
  },
  async update(id, data) {
    if (data?.is_read === true) {
      return request(`/api/notifications/${id}/read`, { method: 'POST' })
    }
    console.warn('base44Client shim: unhandled Notification.update() payload', data)
    return null
  },
}

const pushApi = {
  async registerToken(token, platform) {
    return request('/api/push-tokens', { method: 'POST', body: { token, platform } })
  },
}

const myInvitationsApi = {
  // GET /api/my-invitations already returns each recipient with its full
  // event nested in one call — invitationRecipientsApi.filter() (used
  // elsewhere for generic entity-shaped queries) discards that .event and
  // only keeps .recipient, which is fine for callers that separately
  // cross-reference an already-fetched events list, but MyInvitations.jsx
  // needs the pairing itself, not a lossy projection of it.
  async list() {
    return request('/api/my-invitations')
  },
}

const appApi = {
  // Public, no auth — UpdateAvailableBanner.jsx checks this before the
  // native app necessarily has a signed-in session yet.
  async getVersionInfo() {
    return request('/api/app-version', { auth: false })
  },
  // Audit row per app opening (backend app/routers/app_open.py). "launch"
  // on each launch/page load, "resume" on coming back after a while.
  recordOpen(trigger) {
    return request('/api/app-open', { method: 'POST', body: { trigger } })
  },
}

// --- functions.invoke ---------------------------------------------------

// Reshapes the backend's flat, guest-safe PublicInvitationOut into the
// {recipient, event, displayName} nesting InvitationPage.jsx destructures —
// keeping that page's own code identical to the original's.
function toNestedInvitation(flat) {
  return {
    recipient: {
      id: flat.recipient_id,
      rsvp_status: flat.rsvp_status,
      rsvp_guests_count: flat.rsvp_guests_count,
      guests_count: flat.invited_guests_count,
    },
    event: {
      title: flat.event_title,
      type: flat.event_type,
      date: flat.event_date,
      venue_name: flat.venue_name,
      venue_city: flat.venue_city,
      venue_address: flat.venue_address,
      venue_map_url: flat.venue_map_url,
      cover_image_url: flat.cover_image_url,
      invitation_image_url: flat.invitation_image_url,
      description: flat.description,
      groom_name: flat.groom_name,
      bride_name: flat.bride_name,
      theme_color: flat.theme_color,
    },
    displayName: flat.display_name,
    // Table arrangement / entrance check-in (empty unless the event uses
    // them and the host published the seating).
    eventId: flat.event_id,
    checkinEnabled: !!flat.checkin_enabled,
    tables: flat.tables || [],
    hallPlan: flat.hall_plan || null,
  }
}

const functionHandlers = {
  async getInvitationByToken({ token }) {
    return toNestedInvitation(await request(`/api/invitations/${token}`, { auth: false }))
  },
  async getEventRecipients({ eventId }) {
    const recipients = await request(`/api/events/${eventId}/recipients`)
    return { recipients }
  },
  async createInvitationRecipient(data) {
    const { eventId, externalFullName, guestsCount, groupLabel, side, userId, ...rest } = data
    return request(`/api/events/${eventId}/recipients`, {
      method: 'POST',
      body: {
        ...rest,
        external_full_name: externalFullName,
        guests_count: guestsCount,
        group_label: groupLabel,
        side: side || null,
        user_id: userId,
      },
    })
  },
  async submitRsvp({ recipientId, rsvpStatus, guestsCount, message }) {
    return request(`/api/invitation-recipients/${recipientId}/rsvp`, {
      method: 'POST',
      auth: false,
      body: { rsvp_status: rsvpStatus, guests_count: guestsCount, message },
    })
  },
  async sendOtp({ phone }) {
    return request('/api/otp/send', { method: 'POST', auth: false, body: { phone } })
  },
  async verifyOtpAndLink({ phone, otpCode, recipientId }) {
    return request('/api/otp/verify', {
      method: 'POST',
      auth: false,
      body: { phone, otp_code: otpCode, recipient_id: recipientId },
    })
  },
  async notifyEventRequest(_payload) {
    // EventRequest.create() already notifies admins/managers server-side
    // (see backend/app/routers/event_requests.py) — this call is kept only
    // so RequestEventDialog.jsx's original two-call code doesn't need
    // editing; it's a deliberate no-op here.
    return { success: true }
  },
  async deleteAccount(_payload) {
    await request('/api/account', { method: 'DELETE' })
    return { success: true }
  },
  async sendSupportEmail({ name, email, subject, message }) {
    return request('/api/support-messages', {
      method: 'POST',
      auth: false,
      body: { name, email, subject, message },
    })
  },
  async notifyEventUpdate({ eventId }) {
    return request(`/api/events/${eventId}/notify-update`, { method: 'POST' })
  },
  async sendThankYouSms({ recipientId, message }) {
    return request(`/api/invitation-recipients/${recipientId}/send-thanks`, {
      method: 'POST',
      body: { message },
    })
  },
  async sendThankYouBatch({ eventId, items }) {
    return request(`/api/events/${eventId}/send-thanks-batch`, {
      method: 'POST',
      body: { items: items.map(({ recipientId, message }) => ({ recipient_id: recipientId, message })) },
    })
  },
  async sendReminderBatch({ eventId, recipientIds, details, smsAppUsers }) {
    return request(`/api/events/${eventId}/send-reminders-batch`, {
      method: 'POST',
      body: { recipient_ids: recipientIds, details, sms_app_users: smsAppUsers },
    })
  },
  // Bulk invitations, one batch per call (InvitationsDialog / ImportInvitees).
  async sendInvitationBatch({ eventId, recipientIds }) {
    return request(`/api/events/${eventId}/send-invitations-batch`, {
      method: 'POST',
      body: { recipient_ids: recipientIds },
    })
  },
  async importInvitationBatch({ eventId, guests }) {
    return request(`/api/events/${eventId}/import-invitations-batch`, { method: 'POST', body: { guests } })
  },
  async sendEventReminders({ eventId, ...body }) {
    return request(`/api/events/${eventId}/send-reminders`, { method: 'POST', body })
  },
  async sendInvitationSms({ recipientId }) {
    return request(`/api/invitation-recipients/${recipientId}/resend`, { method: 'POST' })
  },
}

const functionsApi = {
  async invoke(name, payload) {
    const handler = functionHandlers[name]
    if (!handler) {
      throw new Error(`base44Client shim: no handler for functions.invoke('${name}')`)
    }
    return { data: await handler(payload ?? {}) }
  },
}

const integrationsApi = {
  Core: {
    async UploadFile({ file }) {
      // Real Cloud Storage upload via POST /api/uploads (multipart) — see
      // that endpoint's docstring for why it's the project's own Firebase
      // Storage bucket rather than a separately-provisioned one. Not
      // routed through request() above: that helper always JSON-encodes
      // the body and sets Content-Type: application/json, which is wrong
      // for a file — FormData needs the browser to set its own
      // multipart/form-data boundary.
      const formData = new FormData()
      formData.append('file', file)

      const headers = {}
      const token = await firebaseAuth.currentUser?.getIdToken()
      if (token) headers.Authorization = `Bearer ${token}`

      const res = await fetch(`${API_BASE_URL}/api/uploads`, {
        method: 'POST',
        headers,
        body: formData,
      })
      if (!res.ok) {
        let detail
        try {
          detail = (await res.json()).detail
        } catch {
          /* body wasn't JSON */
        }
        throw new ApiError(detail || `upload failed: ${res.status}`, res.status)
      }
      return res.json()
    },
  },
}

// --- table arrangement + entrance check-in -------------------------------
// See backend app/routers/seating.py and checkin.py. Every seating call
// returns the whole SeatingState, so the page just replaces its copy.

const seatingApi = {
  get(eventId) {
    return request(`/api/events/${eventId}/seating`)
  },
  settings(eventId, body) {
    return request(`/api/events/${eventId}/seating/settings`, { method: 'PUT', body })
  },
  addTable(eventId, body) {
    return request(`/api/events/${eventId}/tables`, { method: 'POST', body })
  },
  addTables(eventId, body) {
    return request(`/api/events/${eventId}/tables/bulk`, { method: 'POST', body })
  },
  updateTable(eventId, tableId, body) {
    return request(`/api/events/${eventId}/tables/${tableId}`, { method: 'PATCH', body })
  },
  deleteTable(eventId, tableId) {
    return request(`/api/events/${eventId}/tables/${tableId}`, { method: 'DELETE' })
  },
  addElement(eventId, body) {
    return request(`/api/events/${eventId}/hall-elements`, { method: 'POST', body })
  },
  updateElement(eventId, elementId, body) {
    return request(`/api/events/${eventId}/hall-elements/${elementId}`, { method: 'PATCH', body })
  },
  deleteElement(eventId, elementId) {
    return request(`/api/events/${eventId}/hall-elements/${elementId}`, { method: 'DELETE' })
  },
  // recipients: [{recipient_id, allocations: [{table_id, seats}]}]
  assign(eventId, recipients) {
    return request(`/api/events/${eventId}/seating`, { method: 'PUT', body: { recipients } })
  },
  clear(eventId) {
    return request(`/api/events/${eventId}/seating`, { method: 'DELETE' })
  },
  autoAssign(eventId) {
    return request(`/api/events/${eventId}/seating/auto-assign`, { method: 'POST' })
  },
  // Only the keys present in `fields` change: {side}, {group_label} or both.
  setGrouping(eventId, recipientIds, fields) {
    return request(`/api/events/${eventId}/recipients/grouping`, {
      method: 'PATCH',
      body: { recipient_ids: recipientIds, ...fields },
    })
  },
  groupNames(eventId) {
    return request(`/api/events/${eventId}/groups`)
  },
}

const checkinApi = {
  // Public, no auth: the page behind the QR sign at the entrance.
  event(eventId) {
    return request(`/api/public/checkin/${eventId}`, { auth: false })
  },
  lookup(eventId, { personalToken, phone }) {
    return request(`/api/public/checkin/${eventId}/lookup`, {
      method: 'POST',
      auth: false,
      body: { personal_token: personalToken || null, phone: phone || null },
    })
  },
  checkIn(eventId, { personalToken, phone, peopleArrived }) {
    return request(`/api/public/checkin/${eventId}`, {
      method: 'POST',
      auth: false,
      body: { personal_token: personalToken || null, phone: phone || null, people_arrived: peopleArrived },
    })
  },
  // Host side.
  arrivals(eventId) {
    return request(`/api/events/${eventId}/arrivals`)
  },
  mark(eventId, recipientId, peopleArrived) {
    return request(`/api/events/${eventId}/arrivals`, {
      method: 'POST',
      body: { recipient_id: recipientId, people_arrived: peopleArrived },
    })
  },
  unmark(eventId, recipientId) {
    return request(`/api/events/${eventId}/arrivals/${recipientId}`, { method: 'DELETE' })
  },
  venueCounts(venueId) {
    return request(`/api/venues/${venueId}/arrivals`)
  },
}

// The saved import list of an event (backend app/routers/imported_invitees.py,
// pages/ImportInvitees.jsx): rows kept until their invitation is sent.
const importsApi = {
  async list(eventId) {
    return request(`/api/events/${eventId}/imported-invitees`)
  },
  async save(eventId, guests) {
    return request(`/api/events/${eventId}/imported-invitees`, { method: 'POST', body: { guests } })
  },
  async update(rowId, body) {
    return request(`/api/imported-invitees/${rowId}`, { method: 'PUT', body })
  },
  async remove(rowId) {
    return request(`/api/imported-invitees/${rowId}`, { method: 'DELETE' })
  },
  async send(eventId, ids) {
    return request(`/api/events/${eventId}/imported-invitees/send`, { method: 'POST', body: { ids } })
  },
}

// Affiliate program — backend app/routers/affiliates.py.
const affiliatesApi = {
  byCode: (code) => request(`/api/affiliates/code/${encodeURIComponent(code)}`, { auth: false }),
  claim: (code) => request('/api/referrals/claim', { method: 'POST', body: { code } }),
  mine: () => request('/api/my-affiliate'),
  apply: (data) => request('/api/affiliate-applications', { method: 'POST', body: data }),
  list: () => request('/api/manage/affiliates'),
  create: (data) => request('/api/manage/affiliates', { method: 'POST', body: data }),
  update: (id, data) => request(`/api/manage/affiliates/${id}`, { method: 'PUT', body: data }),
  review: (id, action, sendSms = true) =>
    request(`/api/manage/affiliates/${id}/review`, { method: 'POST', body: { action, send_sms: sendSms } }),
  delete: (id) => request(`/api/manage/affiliates/${id}`, { method: 'DELETE' }),
  commissions: () => request('/api/manage/affiliate-commissions'),
  decide: (id, action, note) =>
    request(`/api/manage/affiliate-commissions/${id}/decision`, { method: 'POST', body: { action, note } }),
  payout: (data) => request('/api/manage/affiliate-payouts', { method: 'POST', body: data }),
  setVenueExcluded: (venueId, excluded) =>
    request(`/api/manage/venues/${venueId}/affiliate-excluded`, {
      method: 'PUT',
      body: { affiliate_excluded: excluded },
    }),
  eventPayment: (eventId) => request(`/api/events/${eventId}/payment`),
  updateEventPayment: (eventId, data) => request(`/api/events/${eventId}/payment`, { method: 'PUT', body: data }),
}

export const base44 = {
  auth: authApi,
  users: usersNamespaceApi,
  imports: importsApi,
  entities: {
    Event: eventsApi,
    InvitationRecipient: invitationRecipientsApi,
    Venue: venuesApi,
    User: usersApi,
    EventRequest: eventRequestsApi,
    Notification: notificationsApi,
    PlannedWedding: plannedWeddingsApi,
  },
  functions: functionsApi,
  seating: seatingApi,
  checkin: checkinApi,
  integrations: integrationsApi,
  push: pushApi,
  app: appApi,
  myInvitations: myInvitationsApi,
  providers: providersApi,
  affiliates: affiliatesApi,
  // City list (backend app/routers/cities.py, lib/cityStore.js). list is
  // public; create/update are admin/manager (Cities screen).
  cities: {
    list: () => request('/api/cities', { auth: false }),
    create: (data) => request('/api/cities', { method: 'POST', body: data }),
    update: (key, data) => request(`/api/cities/${encodeURIComponent(key)}`, { method: 'PUT', body: data }),
  },
  // Admin only — see backend app/routers/audit_log.py.
  auditLog: {
    list: (params) => request('/api/audit-log', { params }),
  },
}
