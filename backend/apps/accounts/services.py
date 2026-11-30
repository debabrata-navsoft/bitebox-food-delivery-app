"""
Sign-in and sessions, a port of the Node API's services/auth.service.js.

Refresh tokens rotate on every use. Each token belongs to a *family* (one sign-in); using a token
that was already rotated (outside a short race window) means it was copied, so the whole family
is revoked. Ending sessions bumps `token_version`, which also kills every access token at once.
"""

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.notifications import emails
from apps.rbac.roles import Role
from apps.uploads.storage import is_uploaded_image_url
from common.api import ApiError

from . import otp
from .models import OtpPurpose, RevokedReason, Session, User, UserStatus
from .serializers import user_json
from .tokens import hash_token, random_token, sign_access_token

logger = logging.getLogger("bitebox.auth")

ROTATION_GRACE = timedelta(seconds=15)
# Checked against when the email is unknown, so both cases take about as long.
_DUMMY_HASH = make_password("bitebox-timing-equaliser")


@dataclass(frozen=True)
class RequestMeta:
    ip: str | None
    user_agent: str


@dataclass(frozen=True)
class IssuedSession:
    user: dict[str, Any]
    access_token: str
    refresh_token: str


# Things other modules do when someone registers (welcome coins, referral attribution, notifying
# admins about new partners). Phase 9 registers them; each runs after commit and never fails
# sign-up.
RegistrationHook = Callable[[User, dict[str, Any], RequestMeta], None]
registration_hooks: list[RegistrationHook] = []
# Checks that run before the account is created and may refuse it with an ApiError, or note what
# they resolved in `data` for the hooks (a referral code: apps/coins/apps.py).
RegistrationCheck = Callable[[dict[str, Any]], None]
registration_checks: list[RegistrationCheck] = []


def _create_session(user: User, meta: RequestMeta, family: str | None = None) -> str:
    raw = random_token()
    # Validate IP before saving — Vercel may send IPv6-mapped or forwarded addresses.
    from django.core.exceptions import ValidationError as DjangoValidationError
    from django.core.validators import validate_ipv46_address

    ip = meta.ip
    if ip:
        try:
            validate_ipv46_address(ip)
        except DjangoValidationError:
            ip = None
    Session.objects.create(
        user=user,
        token_hash=hash_token(raw),
        family=family or str(uuid.uuid4()),
        expires_at=timezone.now() + timedelta(days=settings.REFRESH_TOKEN_TTL_DAYS),
        user_agent=(meta.user_agent or "")[:512],
        ip=ip,
    )
    return raw


def _issue(user: User, meta: RequestMeta, family: str | None = None) -> IssuedSession:
    refresh = _create_session(user, meta, family)
    return IssuedSession(
        user=user_json(user), access_token=sign_access_token(user), refresh_token=refresh
    )


def revoke_all_sessions(user: User, reason: str) -> None:
    Session.objects.filter(user=user, revoked_at__isnull=True).update(
        revoked_at=timezone.now(), revoked_reason=reason
    )


def end_sessions(user: User, reason: str, *, fields: tuple[str, ...] = ()) -> None:
    """
    Saves `fields` of `user` and signs them out everywhere: the token version goes up atomically
    (old access tokens fail) and every refresh session is revoked.
    """
    with transaction.atomic():
        user.token_version = F("token_version") + 1
        user.save(update_fields=[*fields, "token_version", "updated_at"])
        user.refresh_from_db(fields=["token_version"])
        revoke_all_sessions(user, reason)


def _phone_taken(phone: str, exclude: uuid.UUID | None = None) -> bool:
    qs = User.objects.filter(phone=phone)
    return (qs.exclude(pk=exclude) if exclude else qs).exists()


def check_new_account(email: str, phone: str | None) -> None:
    if User.objects.filter(email=email).exists():
        raise ApiError.conflict("An account with this email already exists")
    if phone and _phone_taken(phone):
        raise ApiError.conflict("An account with this phone number already exists")


def signup_needs_code() -> bool:
    """New accounts confirm their email with an emailed code first (SIGNUP_OTP_REQUIRED)."""
    return bool(settings.SIGNUP_OTP_REQUIRED)


def request_signup_code(email: str, phone: str, ip: str | None) -> dict[str, Any]:
    """Step 1 of sign-up: the email and number are free, so email a code to the address.
    While codes are off, says so and the client creates the account at once."""
    check_new_account(email, phone)
    if not signup_needs_code():
        return {"codeRequired": False}
    return {**otp.send_email_code(email, OtpPurpose.REGISTER_EMAIL, ip), "codeRequired": True}


def register(data: dict[str, Any], meta: RequestMeta) -> IssuedSession:
    role = data.get("role") or Role.CUSTOMER
    email, phone = data["email"], data.get("phone") or None
    for check in registration_checks:
        check(data)
    check_new_account(email, phone)
    email_verified_at = None
    if signup_needs_code():
        # Step 2: the account is created only with the code emailed to its address.
        if not data.get("code"):
            raise ApiError.bad_request(
                "Enter the code we sent to your email",
                [{"field": "code", "message": "Enter the 6-digit code"}],
            )
        otp.check_email_code(email, OtpPurpose.REGISTER_EMAIL, data["code"])
        email_verified_at = timezone.now()

    with transaction.atomic():
        user = User.objects.create_user(
            email, data["password"], data["name"], phone=phone, role=role,
            email_verified_at=email_verified_at,
        )  # fmt: skip
        session = _issue(user, meta)
        if not email_verified_at:
            transaction.on_commit(_safe(lambda u, *_: send_email_verification(u), user))
        for hook in registration_hooks:
            transaction.on_commit(_safe(hook, user, data, meta))
    logger.info("User registered", extra={"user_id": str(user.pk), "role": role})
    return session


def _safe(hook: RegistrationHook, *args: Any) -> Callable[[], None]:
    def run() -> None:
        try:
            hook(*args)
        except Exception:
            logger.exception(
                "Registration hook failed", extra={"hook": getattr(hook, "__name__", "?")}
            )

    return run


# Why a non-active account cannot sign in (403 ACCOUNT_BLOCKED), followed by the admin's reason.
BLOCKED_SIGN_IN: dict[str, str] = {
    UserStatus.INACTIVE: "This account is inactive",
    UserStatus.SUSPENDED: "This account has been suspended",
    UserStatus.BLOCKED: "This account is blocked",
}


def _signed_in(user: User, portal: str | None, meta: RequestMeta, *fields: str) -> IssuedSession:
    if user.status != UserStatus.ACTIVE:
        message = BLOCKED_SIGN_IN.get(user.status, BLOCKED_SIGN_IN[UserStatus.SUSPENDED])
        reason = (user.status_reason or "").strip()
        # The details let the sign-in page show the status and reason in a dialog.
        raise ApiError(
            403,
            f"{message}. Reason: {reason}" if reason else message,
            code="ACCOUNT_BLOCKED",
            details=[
                {"field": "status", "message": user.status},
                {"field": "reason", "message": reason},
            ],
        )
    # Each panel has its own sign-in page: a customer can't use the admin login, and so on.
    if portal and user.role != portal:
        raise ApiError.forbidden("This account cannot sign in to this portal")
    user.last_login = timezone.now()
    user.save(update_fields=["last_login", *fields, "updated_at"])
    return _issue(user, meta)


def login_with_code(phone: str, code: str, portal: str | None, meta: RequestMeta) -> IssuedSession:
    """Sign in with the SMS code sent by otp.request_login_code (proves the number, too)."""
    otp.check_code(phone, OtpPurpose.LOGIN, code)
    user = otp.login_user(phone)
    if user is None:  # no code was ever sent to this number, so this cannot happen honestly
        raise ApiError.unauthorized("That code is not right")
    user.phone_verified_at = user.phone_verified_at or timezone.now()
    return _signed_in(user, portal, meta, "phone_verified_at")


def request_phone_verification(user: User, ip: str | None) -> dict[str, Any]:
    if not user.phone:
        raise ApiError.bad_request("Add a phone number to your profile first")
    if user.phone_verified_at:
        raise ApiError.conflict("Your phone number is already verified")
    return otp.send_code(user.phone, OtpPurpose.VERIFY_PHONE, ip, True)


def verify_phone(user: User, code: str) -> User:
    if not user.phone:
        raise ApiError.bad_request("Add a phone number to your profile first")
    otp.check_code(user.phone, OtpPurpose.VERIFY_PHONE, code)
    user.phone_verified_at = timezone.now()
    user.save(update_fields=["phone_verified_at", "updated_at"])
    return user


def send_email_verification(user: User) -> None:
    """Emails a one-time link (EMAIL_VERIFICATION_TTL_HOURS) that confirms the address."""
    if user.email_verified_at:
        return
    token = random_token(32)
    hours = settings.EMAIL_VERIFICATION_TTL_HOURS
    user.email_verification_token_hash = hash_token(token)
    user.email_verification_expires_at = timezone.now() + timedelta(hours=hours)
    user.save(
        update_fields=[
            "email_verification_token_hash",
            "email_verification_expires_at",
            "updated_at",
        ]
    )
    emails.send(
        user.email,
        emails.Email(
            subject="Confirm your BiteBox email",
            title="Confirm your email address",
            name=user.name,
            lines=["Tap the button to confirm this is your email address for BiteBox."],
            action_label="Confirm email",
            action_url=f"{settings.CLIENT_URLS[0]}/verify-email?token={token}",
            note=f"The link works for {hours} hours. If you did not create an account, ignore "
            "this email.",
        ),
    )


def _refuse_verified_email(user: User) -> None:
    if user.email_verified_at:
        raise ApiError.conflict("Your email is already verified")


def request_email_code(user: User, ip: str | None) -> dict[str, Any]:
    """Emails a signed-in person a code that confirms their address (the account page)."""
    _refuse_verified_email(user)
    return otp.send_email_code(user.email, OtpPurpose.VERIFY_EMAIL, ip, user.name)


def verify_email_code(user: User, code: str) -> User:
    _refuse_verified_email(user)
    otp.check_email_code(user.email, OtpPurpose.VERIFY_EMAIL, code)
    user.email_verified_at = timezone.now()
    user.email_verification_token_hash = user.email_verification_expires_at = None
    user.save(
        update_fields=[
            "email_verified_at",
            "email_verification_token_hash",
            "email_verification_expires_at",
            "updated_at",
        ]
    )
    return user


def resend_email_verification(user: User) -> None:
    _refuse_verified_email(user)
    send_email_verification(user)


def verify_email(token: str) -> None:
    # Consume the token atomically so it works once.
    done = User.objects.filter(
        email_verification_token_hash=hash_token(token),
        email_verification_expires_at__gt=timezone.now(),
    ).update(
        email_verified_at=timezone.now(),
        email_verification_token_hash=None,
        email_verification_expires_at=None,
        updated_at=timezone.now(),
    )
    if not done:
        raise ApiError.bad_request("This link is invalid or has expired. Ask for a new one")


def login(data: dict[str, Any], meta: RequestMeta) -> IssuedSession:
    user = User.objects.filter(email=data["email"]).first()
    # Always check a hash, so unknown emails and wrong passwords take the same time.
    ok = (
        user.check_password(data["password"])
        if user
        else check_password(data["password"], _DUMMY_HASH)
    )
    if not user or not ok:
        raise ApiError.unauthorized("Invalid email or password")
    return _signed_in(user, data.get("portal"), meta)


def _session_expired() -> ApiError:
    return ApiError.unauthorized("Session expired, please sign in again")


def refresh(raw_token: str | None, meta: RequestMeta) -> IssuedSession:
    if not raw_token:
        raise ApiError.unauthorized("No session")
    token_hash = hash_token(raw_token)
    now = timezone.now()

    # Rotate atomically: only one request can revoke a live token.
    rotated = Session.objects.filter(
        token_hash=token_hash, revoked_at__isnull=True, expires_at__gt=now
    ).update(revoked_at=now, revoked_reason=RevokedReason.ROTATED)
    session = Session.objects.filter(token_hash=token_hash).select_related("user").first()
    if not rotated:
        if (
            session is None
            or session.revoked_reason != RevokedReason.ROTATED
            or session.revoked_at is None
        ):
            raise _session_expired()
        if now - session.revoked_at >= ROTATION_GRACE:
            # A rotated token came back: it was copied. Revoke the whole family.
            Session.objects.filter(family=session.family, revoked_at__isnull=True).update(
                revoked_at=now, revoked_reason=RevokedReason.REUSE
            )
            logger.warning(
                "Refresh token reuse detected; session family revoked",
                extra={"user_id": str(session.user_id)},
            )
            raise _session_expired()
        # Otherwise two tabs refreshed at the same moment: reissue for the same family.

    # (session is never None here: a rotated row exists)
    if session is None or session.user.status != UserStatus.ACTIVE:
        raise _session_expired()
    return _issue(session.user, meta, session.family)


def logout(raw_token: str | None) -> None:
    if raw_token:
        Session.objects.filter(token_hash=hash_token(raw_token), revoked_at__isnull=True).update(
            revoked_at=timezone.now(), revoked_reason=RevokedReason.LOGOUT
        )


def forgot_password(email: str) -> None:
    user = User.objects.filter(email=email, status=UserStatus.ACTIVE).first()
    if user is None:
        return  # same response either way: never reveal which emails exist
    send_password_reset(user)


def send_password_reset(user: User) -> None:
    """Emails a one-time reset link (PASSWORD_RESET_TTL_MINUTES); forgot-password and support."""
    token = random_token(32)
    minutes = settings.PASSWORD_RESET_TTL_MINUTES
    user.password_reset_token_hash = hash_token(token)
    user.password_reset_expires_at = timezone.now() + timedelta(minutes=minutes)
    user.save(
        update_fields=["password_reset_token_hash", "password_reset_expires_at", "updated_at"]
    )

    emails.send(
        user.email,
        emails.Email(
            subject="Reset your BiteBox password",
            title="Reset your password",
            name=user.name,
            lines=[
                "We got a request to reset your BiteBox password. Tap the button to choose a "
                "new one."
            ],
            action_label="Reset password",
            action_url=f"{settings.CLIENT_URLS[0]}/reset-password?token={token}",
            note=f"The link expires in {minutes} minutes and works once. If you did not ask for "
            "this, you can ignore this email; your password stays the same.",
        ),
    )


def _refuse_current_password(user: User, new_password: str, field: str) -> None:
    """A new password must differ from the one it replaces (reset and change)."""
    if user.check_password(new_password):
        message = "Your new password must be different from your current password"
        raise ApiError.bad_request(message, [{"field": field, "message": message}])


def reset_password(token: str, new_password: str) -> None:
    password = make_password(new_password)
    with transaction.atomic():
        # Consume the token atomically so it works once.
        matched = User.objects.filter(
            password_reset_token_hash=hash_token(token),
            password_reset_expires_at__gt=timezone.now(),
        )
        user = matched.select_for_update().first()
        if user is None:
            raise ApiError.bad_request("This reset link is invalid or has expired")
        _refuse_current_password(user, new_password, "password")
        matched.update(
            password=password,
            password_reset_token_hash=None,
            password_reset_expires_at=None,
            token_version=F("token_version") + 1,
            updated_at=timezone.now(),
        )
        revoke_all_sessions(user, RevokedReason.PASSWORD_CHANGE)


def change_password(user: User, current: str, new: str) -> None:
    if not user.check_password(current):
        raise ApiError.bad_request("Current password is incorrect")
    _refuse_current_password(user, new, "newPassword")
    user.set_password(new)
    end_sessions(user, RevokedReason.PASSWORD_CHANGE, fields=("password",))


def update_profile(user: User, data: dict[str, Any]) -> User:
    fields: list[str] = []
    if "name" in data:
        user.name = data["name"]
        fields.append("name")
    if "phone" in data:
        phone = data["phone"] or None
        if phone and _phone_taken(phone, exclude=user.pk):
            raise ApiError.conflict("An account with this phone number already exists")
        if phone != user.phone:
            user.phone, user.phone_verified_at = phone, None  # a new number must be verified again
            fields += ["phone", "phone_verified_at"]
    if "avatar_url" in data:
        url = data["avatar_url"] or None
        if url and not is_uploaded_image_url(url):
            raise ApiError.bad_request("Upload the photo first")
        user.avatar_url = url
        fields.append("avatar_url")
    if "gender" in data:  # null clears it
        user.gender = data["gender"] or None
        fields.append("gender")
    if fields:
        user.save(update_fields=[*fields, "updated_at"])
    return user
