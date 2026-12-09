import logging
import os

import firebase_admin
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from firebase_admin import auth as firebase_auth
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from app import models, schemas
from app.audit import RequestLogMiddleware
from app.auth import get_app_user
from app.db import get_db
from app.routers import (
    affiliates,
    app_open,
    audit_log,
    checkin,
    cities,
    event_requests,
    events,
    imported_invitees,
    notifications,
    otp,
    planned_weddings,
    providers,
    push_tokens,
    seating,
    support,
    uploads,
    users,
    venues,
    whatsapp_webhook,
)

logger = logging.getLogger(__name__)

# Nothing configured logging for our own modules, so their logger.info
# lines (Pulseem/WhatsApp provider responses, ...) were silently dropped —
# Python's fallback handler only prints WARNING and up. Our "app.*"
# loggers get their own stderr handler at INFO instead; libraries (httpx
# logs every request at INFO) stay as they were.
_app_logger = logging.getLogger("app")
_app_logger.setLevel(logging.INFO)
_app_logger.propagate = False
if not _app_logger.handlers:
    _app_handler = logging.StreamHandler()
    _app_handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    _app_logger.addHandler(_app_handler)

app = FastAPI(title="daawatey backend")
app.include_router(events.router)
app.include_router(notifications.router)
app.include_router(event_requests.router)
app.include_router(users.router)
app.include_router(venues.router)
app.include_router(otp.router)
app.include_router(planned_weddings.router)
app.include_router(support.router)
app.include_router(uploads.router)
app.include_router(push_tokens.router)
app.include_router(providers.router)
app.include_router(audit_log.router)
app.include_router(whatsapp_webhook.router)
app.include_router(seating.router)
app.include_router(checkin.router)
app.include_router(cities.router)
app.include_router(imported_invitees.router)
app.include_router(affiliates.router)
app.include_router(app_open.router)

_allowed_origins = os.environ.get("ALLOWED_ORIGINS", "http://localhost:5173").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Added after CORS, so it wraps it: the logged status is the one the client
# actually got, including requests that crash (logged as 500).
app.add_middleware(RequestLogMiddleware)


@app.exception_handler(DataError)
def handle_data_error(_request: Request, exc: DataError) -> JSONResponse:
    """A handful of endpoints filter directly on a path/body string against
    a Postgres text column (personal_token, ids, tokens) — Postgres itself
    rejects values it can't store as text (a NUL byte is the practical
    case; found via a security test sending `<token>%00` at the public,
    unauthenticated /api/invitations/{token}), and SQLAlchemy surfaces that
    as an unhandled DataError, which FastAPI's default handling turns into
    a bare 500. Malformed input from a client is a 400, not a server
    fault — and a generic 500 with no explanation is worse for everyone,
    including a legitimate caller who made an honest encoding mistake."""
    logger.warning("Rejecting request with a value Postgres can't store: %s", exc)
    return JSONResponse(status_code=400, content={"detail": "Invalid request"})


def _me_response(user: models.User, db: Session) -> schemas.MeResponse:
    return schemas.MeResponse(
        id=user.id,
        uid=user.firebase_uid,
        email=user.email,
        role=user.role,
        first_name=user.first_name,
        last_name=user.last_name,
        nickname=user.nickname,
        town=user.town,
        phone=user.phone,
        preferred_language=user.preferred_language,
        photo_url=user.photo_url,
        profile_complete=user.profile_complete,
        owns_venue=bool(venues.owned_venues(db, user)),
        owns_provider=db.query(models.Provider.id)
        .filter(models.Provider.owner_user_id == user.id)
        .first()
        is not None,
        affiliate_status=(a.status if (a := affiliates.affiliate_for_user(db, user)) else None),
    )


@app.get("/api/healthz")
def healthz() -> dict[str, str]:
    """Liveness check used by Cloud Run and local dev.

    Deliberately NOT at bare /healthz: that path is silently intercepted
    before it reaches the container on Cloud Run (confirmed empirically —
    every other route works fine, /healthz alone 404s with zero corresponding
    log entry, on a freshly deployed, otherwise-healthy revision). Cloud
    Run's own startup/liveness probe here uses a plain TCP check on $PORT,
    not this endpoint, so nothing on the platform side depends on this
    exact path — it only matters for humans/uptime-checks hitting it
    directly, so /api/healthz (proven to route correctly, same prefix as
    everything else) is the safe choice.
    """
    return {"status": "ok"}


@app.get("/api/app-version")
def app_version() -> dict[str, int | None]:
    """Lets the native Android app tell "I'm running an old build" apart
    from "I'm current" — Capacitor bundles the web build into the APK at
    build time (see capacitor.config.ts: no server.url, so no live-reload
    from the internet), so an installed app keeps running whatever JS was
    bundled at its last update regardless of what's since been deployed
    here. No auth (checked before sign-in even completes) and no DB —
    just an env var bumped by hand each time a new Android build is
    uploaded to Play Console; unset means the update-nudge banner simply
    never shows, never a hard failure. ios_version_code is the same thing
    for the iOS app (its CFBundleVersion), bumped once an App Store
    release is live."""
    android = os.environ.get("ANDROID_LATEST_VERSION_CODE")
    ios = os.environ.get("IOS_LATEST_VERSION_CODE")
    return {
        "android_version_code": int(android) if android else None,
        "ios_version_code": int(ios) if ios else None,
    }


@app.get("/api/me", response_model=schemas.MeResponse)
def me(user: models.User = Depends(get_app_user), db: Session = Depends(get_db)) -> schemas.MeResponse:
    """The verified Firebase identity plus the app-level role/profile
    layered on top of it (see BUSINESS_LOGIC.md) — this is what the
    frontend's AppLayout uses to decide navigation and whether to redirect
    to /profile (spec §2's profile-completion enforcement)."""
    return _me_response(user, db)


@app.put("/api/profile", response_model=schemas.MeResponse)
def update_profile(
    body: schemas.ProfileUpdate,
    user: models.User = Depends(get_app_user),
    db: Session = Depends(get_db),
) -> schemas.MeResponse:
    """Flow G step 3: replaces base44.auth.updateMe. PATCH semantics — only
    fields actually sent get updated (see ProfileUpdate's docstring for why)."""
    fields = body.model_dump(exclude_unset=True)
    for field, value in fields.items():
        setattr(user, field, value)
    try:
        db.commit()
    except IntegrityError as exc:
        # users.phone is unique (migrations/versions/0005) — without this,
        # trying to save a phone another account already has crashes here
        # with an unhandled 500 that reaches the browser as a bare "Failed
        # to fetch" (CORS headers don't get attached to an error response
        # from this deep in the middleware stack — see BUSINESS_LOGIC.md).
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="phone_already_in_use",
        ) from exc
    # A phone set or changed here needs the same invitation-linking a
    # phone-OTP login already does (otp.py's verify_otp) — otherwise an
    # Apple/Google/email account that signed up with no phone (2026-09-24:
    # phone stopped being required at login, for Apple App Review 5.1.1)
    # and adds one later here stays a second, disconnected identity from
    # whatever invitation(s) were sent to that phone number. See
    # link_pending_invitations' own docstring for exactly what breaks
    # without this — /my-invitations' own read is already phone-tolerant
    # regardless, but notify_event_update's push/in-app notification is
    # not, and strictly needs recipient.user_id set. Deliberately run
    # *after* the commit above (not folded into it): the queries inside
    # link_pending_invitations would otherwise trigger SQLAlchemy's
    # autoflush on the still-uncommitted phone change, so a genuine
    # uniqueness conflict could raise IntegrityError there instead of
    # inside the try/except that's actually meant to catch it.
    if fields.get("phone"):
        otp.link_pending_invitations(db, user, fields["phone"])
        db.commit()
    db.refresh(user)
    return _me_response(user, db)


@app.delete("/api/account", status_code=204)
def delete_account(
    user: models.User = Depends(get_app_user),
    db: Session = Depends(get_db),
) -> None:
    """deleteAccount. The original just soft-deleted (set role='deleted'),
    a platform-specific sentinel that doesn't map onto a real Role value
    here. This does the real thing instead: removes the app-level row *and*
    the Firebase account itself, so the same identity can't silently get a
    fresh row recreated by get_app_user on a future sign-in."""
    firebase_uid = user.firebase_uid
    db.delete(user)
    db.commit()
    try:
        firebase_auth.delete_user(firebase_uid)
    except firebase_admin.exceptions.FirebaseError:
        # The Postgres row is already gone — the account is effectively
        # deleted from this app's point of view even if the Firebase-side
        # cleanup didn't succeed (e.g. already deleted there). Not
        # re-raising: the caller asked to delete their account and that
        # part succeeded.
        pass
