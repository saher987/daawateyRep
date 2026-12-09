"""SQLAlchemy models — the source of truth for the Postgres schema.

Field names/enums are taken directly from the original Base44 app's entity
definitions (`base44/entities/*.jsonc` in the `zaffaf` source repo), not
guessed from the prose spec — see BUSINESS_LOGIC.md for the reasoning and
the few deliberate deviations (dropped legacy columns, the pending_invites
addition). Alembic migrations (run manually, never on deploy — see
/migrations) are derived from these.
"""

import enum
import uuid
from datetime import date as date_type
from datetime import datetime

from sqlalchemy import (
    ARRAY,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _token() -> str:
    return uuid.uuid4().hex


class Role(str, enum.Enum):
    admin = "admin"
    manager = "manager"
    venue_owner = "venue_owner"
    user = "user"


class EventType(str, enum.Enum):
    wedding = "wedding"
    engagement = "engagement"
    birthday = "birthday"
    graduation = "graduation"
    corporate = "corporate"
    appreciation = "appreciation"
    other = "other"


class EventStatus(str, enum.Enum):
    draft = "draft"
    active = "active"
    completed = "completed"
    cancelled = "cancelled"


class RecipientStatus(str, enum.Enum):
    pending = "pending"
    sent = "sent"
    opened = "opened"
    responded = "responded"
    declined = "declined"


class RsvpStatus(str, enum.Enum):
    pending = "pending"
    accepted = "accepted"
    declined = "declined"
    maybe = "maybe"


class RecipientSide(str, enum.Enum):
    """Which side of the couple an invitee belongs to — the first level of
    seating groups (the second is group_label). Wedding-flavoured on purpose;
    other event types just leave it empty."""

    groom = "groom"
    bride = "bride"
    both = "both"


class EventRequestStatus(str, enum.Enum):
    pending = "pending"
    in_review = "in_review"
    approved = "approved"
    rejected = "rejected"


class NotificationType(str, enum.Enum):
    rsvp_received = "rsvp_received"
    invitation_opened = "invitation_opened"
    event_reminder = "event_reminder"
    event_update = "event_update"


class User(Base):
    """App-level identity/role/profile, keyed by the Firebase uid.

    Firebase Auth proves *who* someone is (spec §2); this table is the only
    source of truth for *what they're allowed to do* (role) and their
    profile. A row is created lazily on first sign-in by
    app.auth.get_app_user — never from anything a client asserts directly.
    """

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    firebase_uid: Mapped[str] = mapped_column(
        String, unique=True, nullable=False, index=True
    )
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False, index=True)
    role: Mapped[Role] = mapped_column(
        SqlEnum(Role, name="role"), nullable=False, default=Role.user
    )
    first_name: Mapped[str | None] = mapped_column(String, nullable=True)
    last_name: Mapped[str | None] = mapped_column(String, nullable=True)
    nickname: Mapped[str | None] = mapped_column(String, nullable=True)
    town: Mapped[str | None] = mapped_column(String, nullable=True)
    # unique (not just indexed): two accounts sharing a phone is exactly
    # what let the phone-OTP login match the wrong (deactivated) one — see
    # migrations/versions/0005_user_phone_unique.py and otp.py. NULL-safe:
    # Postgres UNIQUE never compares NULLs against each other, so the many
    # accounts with no phone at all (Google/Apple sign-ins) are unaffected.
    phone: Mapped[str | None] = mapped_column(String, unique=True, nullable=True, index=True)
    preferred_language: Mapped[str] = mapped_column(String, nullable=False, default="ar")
    last_login: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    photo_url: Mapped[str | None] = mapped_column(String, nullable=True)
    # Admin ban/deactivate, not self-deletion — DELETE /api/account (a user
    # removing their own data) still hard-deletes the row. This is the
    # opposite case: an admin dealing with an unwanted account whose events/
    # invitations/RSVPs real guests still depend on, so the row has to stay.
    # get_app_user rejects any request from a uid mapped to an inactive row,
    # and the deactivate endpoint also disables + revokes the Firebase
    # account itself — see app/routers/users.py.
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow
    )

    @property
    def profile_complete(self) -> bool:
        """AppLayout.jsx's client-side redirect-until-complete gate (and
        Profile.jsx's own save-completion check) both key off this exact
        field rather than re-deriving it — was nickname-less originally
        (spec §2, Flow G's first_name/last_name/town/phone), extended
        2026-09 to also require nickname, then 2026-09-24 to drop phone
        from the requirement entirely: Apple App Review rejected the iOS
        build (guideline 5.1.1) for forcing every account through a gate
        that demanded a phone number before the app was usable at all,
        even for Apple/Google/email sign-ins that never had one to begin
        with. Phone stays central to what it's actually needed for
        (invitation matching, event/venue ownership — see the owner_phones
        migration) without being a hard login-time requirement."""
        return bool(self.first_name and self.last_name and self.nickname and self.town)


class PendingInvite(Base):
    """Replaces Base44's base44.users.inviteUser(email, role) (spec §1) —
    this table has no Base44 equivalent, it's this app's own mechanism.

    An admin/manager creates one of these ahead of time; when that email
    signs in via Firebase for the first time, app.auth.get_app_user consumes
    it and assigns the role. There is no path for a user to grant themselves
    a role — only an existing admin/manager can create the invite.
    """

    __tablename__ = "pending_invites"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String, nullable=False, index=True)
    role: Mapped[Role] = mapped_column(SqlEnum(Role, name="role"), nullable=False)
    # Optional: lets an admin pre-fill the invited person's phone (Users.jsx
    # collects it in the invite form) even though — unlike Base44, which
    # provisions the account immediately — there's no User row to put it on
    # until they actually sign in via Firebase. Copied onto the new row by
    # get_app_user when the invite is consumed.
    phone: Mapped[str | None] = mapped_column(String, nullable=True)
    invited_by_uid: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class Venue(Base):
    """A hall — matches the original Venue entity field-for-field."""

    __tablename__ = "venues"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String, nullable=False)
    city: Mapped[str | None] = mapped_column(String, nullable=True)
    address: Mapped[str | None] = mapped_column(String, nullable=True)
    max_guests: Mapped[int | None] = mapped_column(Integer, nullable=True)
    map_url: Mapped[str | None] = mapped_column(String, nullable=True)
    phone: Mapped[str | None] = mapped_column(String, nullable=True)
    image_url: Mapped[str | None] = mapped_column(String, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Phone, not email: matches every account regardless of how they signed
    # in (phone-OTP accounts get a synthetic placeholder email — see
    # models.User's own phone-uniqueness comment — so email was never a
    # reliable identity to key ownership on). See migrations/versions/0007
    # for the backfill from the old owner_emails this replaced; that old
    # column is left in place on prod (unused by any code from here on) as
    # a one-release safety net rather than dropped immediately.
    owner_phones: Mapped[list[str]] = mapped_column(
        ARRAY(String), nullable=False, default=list
    )
    # A shareholder's venue: events held here never earn an affiliate
    # commission (shareholders' agreement; affiliates.evaluate_commission).
    affiliate_excluded: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow
    )

    events: Mapped[list["Event"]] = relationship(back_populates="venue")


class Event(Base):
    """An event/invitation. Matches the original Event entity: bilingual
    fields (`_ar`/`_he` suffixes), inline venue fields *plus* an optional
    `venue_id` reference (a venue doesn't have to exist as its own row),
    wedding-specific `groom_name`/`bride_name` kept generic across all
    event_types exactly as the original did."""

    __tablename__ = "events"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(String, nullable=False)
    title_ar: Mapped[str | None] = mapped_column(String, nullable=True)
    event_type: Mapped[EventType] = mapped_column(
        SqlEnum(EventType, name="event_type"), nullable=False, default=EventType.wedding
    )
    date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    venue_name: Mapped[str] = mapped_column(String, nullable=False)
    venue_city: Mapped[str | None] = mapped_column(String, nullable=True)
    venue_address: Mapped[str | None] = mapped_column(String, nullable=True)
    venue_map_url: Mapped[str | None] = mapped_column(String, nullable=True)
    venue_id: Mapped[str | None] = mapped_column(ForeignKey("venues.id"), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    description_ar: Mapped[str | None] = mapped_column(Text, nullable=True)
    invitation_greeting: Mapped[str | None] = mapped_column(Text, nullable=True)
    invitation_greeting_he: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The WhatsApp invitation's own text ({{2}} of the universal template),
    # kept apart from invitation_greeting, which stays the SMS/email text.
    whatsapp_invitation_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Hand-written thank-you template with [first_name]-style placeholders,
    # filled per invitee on the frontend (lib/thankYouMessage.js).
    thank_you_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The WhatsApp thank-you template's {{event_name}} / {{event_owners}},
    # set by hand, never derived from title / host_name. Until both are
    # set, thank-yous for the event go by SMS.
    thank_you_event_name: Mapped[str | None] = mapped_column(String, nullable=True)
    thank_you_event_owners: Mapped[str | None] = mapped_column(String, nullable=True)
    # Reminder texts (placeholders filled server-side, see events.py
    # send_reminders): one for guests who accepted, one for guests who
    # haven't replied (pending/maybe). Saved from the reminder dialog on
    # each send; null means the dialog's defaults.
    reminder_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    reminder_message_pending: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The current reminder format: just the free-text middle ({{2}} of the
    # WhatsApp reminder templates), shared by both groups; the greeting and
    # the closing line are fixed (events.py _reminder_messages). The two
    # fields above are the old full-text format, still used by app builds
    # that predate it. Null means the dialog's default.
    reminder_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    cover_image_url: Mapped[str | None] = mapped_column(String, nullable=True)
    invitation_image_url: Mapped[str | None] = mapped_column(String, nullable=True)
    groom_name: Mapped[str | None] = mapped_column(String, nullable=True)
    bride_name: Mapped[str | None] = mapped_column(String, nullable=True)
    host_name: Mapped[str | None] = mapped_column(String, nullable=True)
    host_phone: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[EventStatus] = mapped_column(
        SqlEnum(EventStatus, name="event_status"), nullable=False, default=EventStatus.draft
    )
    max_guests: Mapped[int | None] = mapped_column(Integer, nullable=True)
    theme_color: Mapped[str] = mapped_column(String, nullable=False, default="#B8860B")
    # Phone-based, same reasoning as Venue.owner_phones — replaces the old
    # owner_email/owner_emails/manager_emails (email-keyed, unreliable now
    # that phone-OTP accounts carry a synthetic placeholder email). See
    # migrations/versions/0007 for the backfill.
    owner_phones: Mapped[list[str]] = mapped_column(
        ARRAY(String), nullable=False, default=list
    )
    manager_phones: Mapped[list[str]] = mapped_column(
        ARRAY(String), nullable=False, default=list
    )
    # Table arrangement and entrance check-in are optional per event, each
    # behind its own switch (off = the event works exactly as before). See
    # app/routers/seating.py and app/routers/checkin.py.
    seating_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    checkin_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    # Guests see their table (invitation page, entrance check-in) only once
    # the host publishes the seating.
    seating_published: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    seating_locked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Affiliate program (affiliates.py, the payment card on EventDetails):
    # what the customer pays for this event, and when the team marked it
    # paid. Payment itself happens outside the app; marking it paid is what
    # creates the referring affiliate's commission.
    price: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_uid: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow
    )

    venue: Mapped[Venue | None] = relationship(back_populates="events")
    recipients: Mapped[list["InvitationRecipient"]] = relationship(
        back_populates="event", cascade="all, delete-orphan"
    )


class InvitationRecipient(Base):
    """One invitee per event. Matches the original InvitationRecipient
    entity, minus the fields it marked "Legacy" (full_name, invitation_token,
    invitation_status, sent_date, opened_date) — each was already superseded
    by a newer parallel field there (external_full_name, personal_token,
    status, first_opened_at/last_opened_at); no reason to carry that
    migration debt into a fresh app. See BUSINESS_LOGIC.md."""

    __tablename__ = "invitation_recipients"
    __table_args__ = (
        UniqueConstraint("personal_token", name="uq_invitation_recipients_personal_token"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"), nullable=False, index=True)
    event_creator_id: Mapped[str] = mapped_column(String, nullable=False)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    external_full_name: Mapped[str | None] = mapped_column(String, nullable=True)
    nickname: Mapped[str | None] = mapped_column(String, nullable=True)
    first_name: Mapped[str | None] = mapped_column(String, nullable=True)
    last_name: Mapped[str | None] = mapped_column(String, nullable=True)
    phone: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    email: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    personal_token: Mapped[str] = mapped_column(String, nullable=False, default=_token)
    status: Mapped[RecipientStatus] = mapped_column(
        SqlEnum(RecipientStatus, name="recipient_status"),
        nullable=False,
        default=RecipientStatus.pending,
    )
    first_opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    open_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Times the invitation actually went out (initial invite + resends),
    # counting only sends where at least one channel succeeded.
    sent_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # The WhatsApp message (wamid) whose delivery failure this guest was
    # already sent the SMS fallback for — so a webhook Meta delivers twice
    # can't text them twice. See events.py's send_invitation_sms_fallback.
    sms_fallback_wamid: Mapped[str | None] = mapped_column(String, nullable=True)
    # Event reminders that actually went out (push or SMS), and when the
    # last one did — the reminder dialog skips already-reminded guests.
    reminder_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    last_reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # When the last thank-you to this guest actually went out (WhatsApp or
    # SMS) — the bulk thank-you skips already-thanked guests by default.
    thanked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The SMS text of the last thank-you that went out by WhatsApp, exactly
    # as filled in by the dialog: if Meta later reports that WhatsApp as
    # undelivered, the webhook sends this instead (send_thanks_sms_fallback).
    thanks_sms: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verified_phone: Mapped[str | None] = mapped_column(String, nullable=True)
    rsvp_status: Mapped[RsvpStatus] = mapped_column(
        SqlEnum(RsvpStatus, name="rsvp_status"), nullable=False, default=RsvpStatus.pending
    )
    rsvp_guests_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rsvp_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    rsvp_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    guests_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # Seating groups, two levels: the side (groom/bride/both, empty = none)
    # and the host's own group name within it ("school friends").
    side: Mapped[RecipientSide | None] = mapped_column(
        SqlEnum(RecipientSide, name="recipient_side"), nullable=True
    )
    group_label: Mapped[str | None] = mapped_column(String, nullable=True)
    # CITY_KEYS key, optionally typed in by the inviter for a guest with no
    # account. A linked User's own town takes precedence (_attach_towns).
    town: Mapped[str | None] = mapped_column(String, nullable=True)
    # Words after the name in the greeting but not part of it, e.g.
    # "وعائلته" / "وخطيبته" — "حضرة السيد فرنسيس صباح وعائلته".
    name_suffix: Mapped[str | None] = mapped_column(String, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow
    )

    event: Mapped[Event] = relationship(back_populates="recipients")


class EventTable(Base):
    """One table on an event's hall plan. Positions are in plan units on a
    fixed 760x560 plan (the frontend scales it). Capacity is derived from
    the chair fields, never stored: a round table uses seats_round, a
    rectangular one the four sides (seats_bottom = 0 is "one side only")."""

    __tablename__ = "event_tables"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    event_id: Mapped[str] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Text, so "A1" / "VIP" work as well as "12".
    number: Mapped[str] = mapped_column(String, nullable=False)
    label: Mapped[str | None] = mapped_column(String, nullable=True)
    zone: Mapped[str | None] = mapped_column(String, nullable=True)
    shape: Mapped[str] = mapped_column(String, nullable=False, default="round")
    seats_round: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    seats_top: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    seats_bottom: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    seats_left: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    seats_right: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    x: Mapped[int] = mapped_column(Integer, nullable=False, default=380)
    y: Mapped[int] = mapped_column(Integer, nullable=False, default=280)
    rotation: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow
    )

    @property
    def capacity(self) -> int:
        if self.shape == "round":
            return self.seats_round
        return self.seats_top + self.seats_bottom + self.seats_left + self.seats_right


class SeatingAssignment(Base):
    """How many of an invitation's guests sit at one table. Usually one row
    per invitation; several rows mean the family is split across tables."""

    __tablename__ = "seating_assignments"
    __table_args__ = (
        UniqueConstraint("recipient_id", "table_id", name="uq_seating_assignment_recipient_table"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    recipient_id: Mapped[str] = mapped_column(
        ForeignKey("invitation_recipients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    table_id: Mapped[str] = mapped_column(
        ForeignKey("event_tables.id", ondelete="CASCADE"), nullable=False, index=True
    )
    seats: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )


HALL_ELEMENT_KINDS = ("stage", "dance_floor", "buffet", "entrance", "photo", "other")


class ImportedInvitee(Base):
    """A row saved on an event's import page (ImportInvitees.jsx) that hasn't
    been invited yet. Its own table, not invitation_recipients, on purpose:
    everything guest-facing (My invitations, reminders, stats, seating,
    check-in) reads that table and must never see someone who wasn't invited.
    Sending the invitation creates the real recipient and deletes this row
    (imported_invitees.py); a row that couldn't be sent stays, with why."""

    __tablename__ = "imported_invitees"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    event_id: Mapped[str] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    nickname: Mapped[str | None] = mapped_column(String, nullable=True)
    first_name: Mapped[str | None] = mapped_column(String, nullable=True)
    last_name: Mapped[str | None] = mapped_column(String, nullable=True)
    name_suffix: Mapped[str | None] = mapped_column(String, nullable=True)
    # Nullable: a file row without a number is kept so it can be completed.
    phone: Mapped[str | None] = mapped_column(String, nullable=True)
    town: Mapped[str | None] = mapped_column(String, nullable=True)
    # What the file said when it isn't a town/side we know, shown as a warning.
    town_text: Mapped[str | None] = mapped_column(String, nullable=True)
    side_text: Mapped[str | None] = mapped_column(String, nullable=True)
    guests_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    side: Mapped[RecipientSide | None] = mapped_column(
        SqlEnum(RecipientSide, name="recipient_side"), nullable=True
    )
    group_label: Mapped[str | None] = mapped_column(String, nullable=True)
    # Why the last send didn't go out; cleared when the row is edited.
    last_error: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class HallElement(Base):
    """Something drawn on the hall plan that isn't a table (stage, dance
    floor, ...). x/y is the centre, in the same plan units as EventTable."""

    __tablename__ = "event_hall_elements"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    event_id: Mapped[str] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String, nullable=False)
    label: Mapped[str | None] = mapped_column(String, nullable=True)
    x: Mapped[int] = mapped_column(Integer, nullable=False)
    y: Mapped[int] = mapped_column(Integer, nullable=False)
    w: Mapped[int] = mapped_column(Integer, nullable=False)
    h: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )


CHECK_IN_METHODS = ("qr_self", "usher", "host_manual")


class CheckIn(Base):
    """An invitation's arrival at the entrance. One row per invitation: a
    second scan updates people_arrived instead of counting them twice."""

    __tablename__ = "check_ins"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    event_id: Mapped[str] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    recipient_id: Mapped[str] = mapped_column(
        ForeignKey("invitation_recipients.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    people_arrived: Mapped[int] = mapped_column(Integer, nullable=False)
    method: Mapped[str] = mapped_column(String, nullable=False, default="qr_self")
    checked_in_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow
    )


class PlannedWedding(Base):
    """A future-wedding lead, surfaced to venue owners filtered by city."""

    __tablename__ = "planned_weddings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    owner_name: Mapped[str] = mapped_column(String, nullable=False)
    phone: Mapped[str | None] = mapped_column(String, nullable=True)
    date: Mapped[date_type] = mapped_column(Date, nullable=False)
    city: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )


class EventRequest(Base):
    """A regular user's request for an event to be created on their behalf."""

    __tablename__ = "event_requests"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(String, nullable=False)
    details: Mapped[str] = mapped_column(Text, nullable=False)
    requester_name: Mapped[str | None] = mapped_column(String, nullable=True)
    requester_phone: Mapped[str | None] = mapped_column(String, nullable=True)
    requester_email: Mapped[str | None] = mapped_column(String, nullable=True)
    # Not part of the original entity — a harmless addition that lets a
    # request be tied back to the Firebase account that filed it, when
    # there is one (guests can also file requests unauthenticated).
    requester_uid: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[EventRequestStatus] = mapped_column(
        SqlEnum(EventRequestStatus, name="event_request_status"),
        nullable=False,
        default=EventRequestStatus.pending,
    )
    admin_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The affiliate code typed (or filled from a /r/<code> link) on
    # RequestEventDialog — kept as typed, even when it matched no affiliate.
    referral_code: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow
    )


class Notification(Base):
    """In-app notification targeted by email, polled every 30s by AppLayout
    in the original — same polling model here."""

    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    # ondelete="SET NULL" on both: a notification is a standalone record of
    # something that happened ("you were invited to X") — it must survive
    # the event/recipient it references being deleted later (e.g. DELETE
    # /api/invitation-recipients/{id}), not block the delete with a FK
    # violation. is_read history is worth keeping even once the pointer
    # goes stale; the frontend already treats event_id/recipient_id as
    # optional.
    event_id: Mapped[str | None] = mapped_column(
        ForeignKey("events.id", ondelete="SET NULL"), nullable=True
    )
    recipient_id: Mapped[str | None] = mapped_column(
        ForeignKey("invitation_recipients.id", ondelete="SET NULL"), nullable=True
    )
    type: Mapped[NotificationType] = mapped_column(
        SqlEnum(NotificationType, name="notification_type"), nullable=False
    )
    title: Mapped[str] = mapped_column(String, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    target_user_email: Mapped[str] = mapped_column(String, nullable=False, index=True)
    # In-app path the Notifications page opens on tap, for notifications
    # that aren't about one event (e.g. "/event-requests"). event_id's own
    # page is used when this is empty.
    link: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )


class OtpVerification(Base):
    """6-digit OTP codes for guest phone verification, 10-minute expiry,
    single-use. See BUSINESS_LOGIC.md for a real gap this fixes: the
    original never actually sent this via SMS — it returned the code
    directly in the API response (`otp_preview`), which is a dead end for
    real security. This app sends it via the same Pulseem integration used
    for invitations instead."""

    __tablename__ = "otp_verifications"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    phone: Mapped[str] = mapped_column(String, nullable=False, index=True)
    otp_code: Mapped[str] = mapped_column(String, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Failed /otp/verify guesses against this specific code. A 6-digit code
    # is only 1,000,000 possibilities and this endpoint has no auth — with
    # no cap, an attacker who knows a phone number could script through all
    # of them well within the 10-minute expiry and verify without ever
    # receiving the SMS. Locking the code out (is_used=True) after
    # _MAX_VERIFY_ATTEMPTS wrong guesses, combined with the send-side
    # cooldown in otp.py, bounds the real attempt budget to a few dozen
    # guesses per 10-minute window instead of a million.
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )


class PushToken(Base):
    """One FCM registration token per signed-in device (web browser, or the
    native Android/iOS app) — a user with the app open on two phones has two
    rows. app.integrations.push sends to every row for a user, and prunes
    whichever ones FCM reports back as unregistered (uninstalled app,
    cleared browser data, token rotated) rather than retrying them forever.

    ondelete="CASCADE" (unlike Notification's SET NULL, or
    InvitationRecipient's no-ondelete/RESTRICT): a push token has no
    standalone value once the account it's registered to is gone —
    DELETE /api/account (main.py) does a plain db.delete(user), relying on
    the DB to drop these rows itself rather than needing its own explicit
    cleanup step."""

    __tablename__ = "push_tokens"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Globally unique, not just per-user: the same token re-registering
    # (e.g. a page reload calling getToken() again) should update the
    # existing row rather than accumulate duplicates, and if a device ever
    # legitimately changes hands, the new owner's registration naturally
    # takes it over from whichever user_id last held it.
    token: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    platform: Mapped[str] = mapped_column(String, nullable=False)  # "web" | "android" | "ios"
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow
    )


class ProviderCategory(Base):
    """A kind of event professional (photographers, makeup artists, ...).
    A table rather than an enum so admins/managers can add, rename,
    reorder or hide categories from the app without a deploy."""

    __tablename__ = "provider_categories"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    name_ar: Mapped[str] = mapped_column(String, nullable=False)
    name_he: Mapped[str] = mapped_column(String, nullable=False)
    # A key into the frontend's fixed icon list (lib/providerIcons.js).
    icon: Mapped[str] = mapped_column(String, nullable=False, default="sparkles")
    # Optional cover photo for the category card on the services page. When
    # empty the card falls back to the icon above.
    image_url: Mapped[str | None] = mapped_column(String, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )


class Provider(Base):
    """An event professional listed in the app's public directory. Exactly
    one category each. Only is_published rows are ever visible to the
    public endpoints; everything else is admin/manager-only."""

    __tablename__ = "providers"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    # No ondelete: a category that still has providers can't be deleted
    # (provider_categories' DELETE returns 409 for that case first).
    category_id: Mapped[str] = mapped_column(
        ForeignKey("provider_categories.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    city: Mapped[str | None] = mapped_column(String, nullable=True)
    address: Mapped[str | None] = mapped_column(String, nullable=True)
    map_url: Mapped[str | None] = mapped_column(String, nullable=True)
    phone: Mapped[str | None] = mapped_column(String, nullable=True)
    # Empty means "same as phone" — most businesses use one number for both.
    whatsapp: Mapped[str | None] = mapped_column(String, nullable=True)
    instagram_url: Mapped[str | None] = mapped_column(String, nullable=True)
    facebook_url: Mapped[str | None] = mapped_column(String, nullable=True)
    website_url: Mapped[str | None] = mapped_column(String, nullable=True)
    description_ar: Mapped[str | None] = mapped_column(Text, nullable=True)
    description_he: Mapped[str | None] = mapped_column(Text, nullable=True)
    logo_url: Mapped[str | None] = mapped_column(String, nullable=True)
    cover_url: Mapped[str | None] = mapped_column(String, nullable=True)
    gallery_urls: Mapped[list[str]] = mapped_column(
        ARRAY(String), nullable=False, default=list
    )
    price_from: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_featured: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Self-listing ("List your business"): the user who submitted it, NULL
    # for listings admins/managers added. SET NULL so deleting the account
    # leaves the listing for admins to keep or remove.
    owner_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # pending / approved / rejected (see PROVIDER_REVIEW_STATUSES). Only
    # is_published decides public visibility; this is the review queue.
    review_status: Mapped[str] = mapped_column(
        String, nullable=False, default="approved", server_default="approved"
    )
    # Shown to the owner when a submission is rejected.
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow
    )


PROVIDER_REVIEW_STATUSES = ("pending", "approved", "rejected")


class ProviderContactClick(Base):
    """One tap on a provider's call/WhatsApp/Instagram/... button — the
    numbers admins see per provider. Recorded anonymously (the directory
    is public), so these are indicative counts, not verified leads."""

    __tablename__ = "provider_contact_clicks"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    provider_id: Mapped[str] = mapped_column(
        ForeignKey("providers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, index=True
    )


class AuditLog(Base):
    """One row per meaningful action (an admin deactivating a user, a
    manager activating an event, reminders going out, ...) — written by
    app.audit.audit() from the endpoint itself, in the same transaction as
    the change, so a row exists exactly when the action went through.
    Append-only: nothing in the API updates or deletes these.

    The actor's role/name/phone/email are copied in at write time rather
    than joined from users: the entry has to keep reading correctly after
    that user is renamed, changes role, or deletes their account — which is
    also why actor_user_id isn't a foreign key. `environment` matters here
    specifically because staging shares prod's database (ARCHITECTURE.md).
    Every request (audited or not) also gets a structured line in Cloud
    Logging — see app.audit.RequestLogMiddleware."""

    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_log_entity", "entity_type", "entity_id"),)

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, nullable=False, index=True
    )
    environment: Mapped[str] = mapped_column(String, nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    actor_role: Mapped[str | None] = mapped_column(String, nullable=True)
    actor_name: Mapped[str | None] = mapped_column(String, nullable=True)
    actor_phone: Mapped[str | None] = mapped_column(String, nullable=True)
    actor_email: Mapped[str | None] = mapped_column(String, nullable=True)
    action: Mapped[str] = mapped_column(String, nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String, nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String, nullable=True)
    # What the entity was called at the time (event title, user name, ...)
    # — still readable after the entity itself is deleted.
    entity_label: Mapped[str | None] = mapped_column(String, nullable=True)
    # {field: [old, new]} for edits.
    changes: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # Action-specific details: counts sent, review decision, ...
    meta: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    platform: Mapped[str | None] = mapped_column(String, nullable=True)
    ip: Mapped[str | None] = mapped_column(String, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String, nullable=True)
    # Same id as the request's Cloud Logging line, to go from one to the other.
    request_id: Mapped[str | None] = mapped_column(String, nullable=True)


class Affiliate(Base):
    """An outside partner (wedding planner, photographer, ...) who refers
    customers with a personal code and earns a commission on their first
    paid event (affiliates.py). Added by the team (Affiliates page) or by
    the partner applying from BecomePartner, then approved."""

    __tablename__ = "affiliates"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String, nullable=False)
    # Stored normalized (972...), unique: one affiliate per person. Their
    # "My referrals" page finds them by the signed-in user's phone.
    phone: Mapped[str] = mapped_column(String, nullable=False, unique=True, index=True)
    kind: Mapped[str | None] = mapped_column(String, nullable=True)
    # Upper-case letters and digits, what goes in daawatey.com/r/<code>.
    code: Mapped[str] = mapped_column(String, nullable=False, unique=True, index=True)
    # Percent of the event price: first paid event / any later one.
    commission_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    repeat_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # pending (applied, waiting for the team) / active / inactive / rejected.
    status: Mapped[str] = mapped_column(String, nullable=False, default="active")
    # A shareholder or partner: tracked, but never paid a commission.
    excluded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # What the applicant wrote on BecomePartner ("how will you refer us").
    application_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    accepted_terms_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow
    )


class Referral(Base):
    """Customer (by phone) -> the affiliate who referred them. One row per
    phone: the first referral wins, so affiliates can't take each other's
    customers. Created from a /r/<code> link (after sign-in), the code on
    RequestEventDialog, or by the team on an event's payment card."""

    __tablename__ = "referrals"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    affiliate_id: Mapped[str] = mapped_column(
        ForeignKey("affiliates.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Normalized (972...), the same form as Event.owner_phones.
    phone: Mapped[str] = mapped_column(String, nullable=False, unique=True, index=True)
    name: Mapped[str | None] = mapped_column(String, nullable=True)
    # link / request_form / admin
    source: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )


class AffiliateCommission(Base):
    """What an affiliate earns for one paid event. Created when the team
    marks the event paid and every rule passes (affiliates.evaluate_commission);
    pending -> approved -> paid (monthly payout), or rejected."""

    __tablename__ = "affiliate_commissions"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    affiliate_id: Mapped[str] = mapped_column(
        ForeignKey("affiliates.id", ondelete="CASCADE"), nullable=False, index=True
    )
    referral_id: Mapped[str | None] = mapped_column(
        ForeignKey("referrals.id", ondelete="SET NULL"), nullable=True
    )
    # SET NULL, not CASCADE: a commission already paid stays on the books
    # after its event is deleted; event_title keeps it readable.
    event_id: Mapped[str | None] = mapped_column(
        ForeignKey("events.id", ondelete="SET NULL"), nullable=True, unique=True
    )
    event_title: Mapped[str] = mapped_column(String, nullable=False)
    event_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    customer_name: Mapped[str | None] = mapped_column(String, nullable=True)
    event_price: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    pct: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    is_first: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # pending / approved / rejected / paid
    status: Mapped[str] = mapped_column(String, nullable=False, default="pending", index=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payout_reference: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )


class City(Base):
    """The city list behind every city picker (frontend CitySelect), kept
    here so an admin can add or rename one from the Cities screen without a
    new app version. `key` is what users/events/venues/... store in their
    city/town columns; it never changes once created. Seeded by migration
    0034 from the list that used to live in frontend/src/lib/cities.js.
    Hidden cities (is_active False) leave the pickers but keep their names,
    so rows that already use them still read correctly. "other" is not a
    row: the frontend always adds it last."""

    __tablename__ = "cities"

    key: Mapped[str] = mapped_column(String, primary_key=True)
    name_ar: Mapped[str] = mapped_column(String, nullable=False)
    name_he: Mapped[str] = mapped_column(String, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow
    )
