"""
The rider's side (Node: services/delivery-partner.service.js): profile, vehicle, going online
and offline, position reports, and the admin list of riders.
"""

import contextlib
import uuid
from datetime import datetime
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import BooleanField, Count, Exists, ExpressionWrapper, OuterRef, Q, QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.serializers import user_json
from apps.kyc import services as kyc
from apps.kyc.models import DocumentStatus, KycDocument, PayoutAccount
from apps.notifications.services import notify, notify_admins
from apps.orders import presenters
from apps.orders.models import Order, OrderStatus
from apps.rbac.roles import Permission, Role
from apps.restaurants.presenters import geo_json, rating_json
from common.api import ApiError
from common.filters import Facet, apply_facets, with_facets
from common.geo import GeoPoint, haversine_m
from common.pagination import Page, paginate

from .models import (
    VERIFICATION_TRANSITIONS,
    AvailabilitySource,
    DeliveryPartner,
    RiderAvailabilityLog,
    RiderVehicle,
    VehicleType,
    VerificationStatus,
)

V = VerificationStatus
# (notification type, title, body) per decision.
VERIFICATION_NOTICE = {
    V.APPROVED: ("rider.verified", "You are verified", "You can go online and start delivering."),
    V.REJECTED: (
        "rider.rejected",
        "Your verification was not approved",
        "See the reason on the Verification page.",
    ),
    V.RESUBMISSION_REQUESTED: (
        "rider.documents_needed",
        "Please update your documents",
        "Fix what is asked on the Verification page, then send it for review again.",
    ),
}

# Why the system took a rider offline when an admin withdrew their verification.
VERIFICATION_OFFLINE_REASON = {
    V.REJECTED: "Verification rejected",
    V.RESUBMISSION_REQUESTED: "Documents requested again",
}


def get_or_create_profile(user: User) -> DeliveryPartner:
    """The rider's profile, created on first use."""
    profile = DeliveryPartner.objects.select_related("vehicle").filter(user=user).first()
    if profile:
        return profile
    try:
        with transaction.atomic():
            return DeliveryPartner.objects.create(user=user)
    except IntegrityError:  # created concurrently
        return DeliveryPartner.objects.get(user=user)


def rider_user(user_id: uuid.UUID) -> User:
    user = User.objects.filter(pk=user_id, role=Role.DELIVERY).first()
    if user is None:
        raise ApiError.not_found("Delivery partner not found")
    return user


def vehicle_of(profile: DeliveryPartner) -> RiderVehicle | None:
    try:
        return profile.vehicle
    except RiderVehicle.DoesNotExist:
        return None


# List filter: riders still waiting on themselves (status pending, something not sent yet).
NOT_SUBMITTED = "not_submitted"
P = "delivery_partner__"  # from a user to their rider profile
AVAILABILITY_VALUES = ("online", "offline", "busy")
AVAILABILITY = {
    "online": Q(**{f"{P}is_online": True, f"{P}active_order__isnull": True}),
    "busy": Q(**{f"{P}is_online": True, f"{P}active_order__isnull": False}),
    "offline": Q(**{f"{P}is_online": False}) | Q(delivery_partner__isnull=True),
}
# Facets (and filters) shared by both admin rider lists (this one and accounts.FACETS).
AVAILABILITY_FACET = Facet("availability", values=AVAILABILITY_VALUES, cases=AVAILABILITY)
VEHICLE_TYPE_FACET = Facet(
    "vehicle_type", values=VehicleType.values, field=f"{P}vehicle__vehicle_type"
)
ZONE_FACET = Facet("zone", field=f"{P}zone", ignore_case=True)  # the zones that occur, by count


def with_submitted(users: QuerySet[User]) -> QuerySet[User]:
    """
    Annotates `submitted`: the rider has sent everything an admin checks, so a pending rider is
    really waiting for review. That is each required document (not rejected), a bank account, the
    home address and the vehicle. Until then they are "not submitted", not "in review".
    """
    kinds = kyc.KINDS_FOR[Role.DELIVERY]
    all_documents = (
        KycDocument.objects.filter(user=OuterRef("pk"), kind__in=kinds)
        .exclude(status=DocumentStatus.REJECTED)
        .order_by()
        .values("user")
        .annotate(n=Count("kind", distinct=True))
        .filter(n=len(kinds))
    )
    return users.annotate(
        submitted=ExpressionWrapper(
            Q(
                Exists(all_documents),
                Exists(PayoutAccount.objects.filter(user=OuterRef("pk"))),
                delivery_partner__address__isnull=False,
                delivery_partner__vehicle__isnull=False,
            ),
            output_field=BooleanField(),
        )
    )


def is_submitted(user_id: uuid.UUID) -> bool:
    return with_submitted(User.objects.filter(pk=user_id)).filter(Q(submitted=True)).exists()


def profile_json(profile: DeliveryPartner) -> dict[str, Any]:
    vehicle = vehicle_of(profile)
    data: dict[str, Any] = {
        "id": str(profile.pk),
        "user": str(profile.user_id),
        "is_online": profile.is_online,
        "current_offer": str(profile.current_offer_id) if profile.current_offer_id else None,
        "active_order": str(profile.active_order_id) if profile.active_order_id else None,
        "last_assigned_at": profile.last_assigned_at,
        "completed_deliveries": profile.completed_deliveries,
        "rating": rating_json(profile),
        "address": profile.address,
        "emergency_contact": contact_json(profile.emergency_contact),
        "verification": {
            "status": profile.verification_status,
            "reason": profile.verification_reason or None,
            "verified_at": profile.verified_at,
            "submitted": is_submitted(profile.user_id),
        },
        "created_at": profile.created_at,
        "updated_at": profile.updated_at,
    }
    if vehicle:
        data["vehicle_type"] = vehicle.vehicle_type
        if vehicle.vehicle_number:
            data["vehicle_number"] = vehicle.vehicle_number
    if profile.location:
        data["location"] = geo_json(profile.location)
    if profile.location_updated_at:
        data["location_updated_at"] = profile.location_updated_at
    if profile.location_accuracy_m is not None:
        data["location_accuracy"] = profile.location_accuracy_m
    return data


def dashboard(user: User) -> dict[str, Any]:
    """Profile + the offer waiting for them + the order they carry: the whole dashboard."""
    from apps.dispatch.models import AssignmentStatus

    profile = get_or_create_profile(user)  # read fresh, with the vehicle
    offer = (
        presenters.with_details(
            Order.objects.filter(
                pk=profile.current_offer_id,
                status=OrderStatus.READY_FOR_PICKUP,
                assignments__rider=user,
                assignments__status=AssignmentStatus.OFFERED,
            )
        ).first()
        if profile.current_offer_id
        else None
    )
    active = (
        presenters.load(profile.active_order_id, delivery_partner=user)
        if profile.active_order_id
        else None
    )
    offer_json = None
    if offer is not None:
        offer_json = presenters.present_for_rider(offer, user.pk)
        offer_json["pickup_distance_meters"] = _pickup_distance(profile, offer)
    return {
        "profile": profile_json(profile),
        "offer": offer_json,
        "active_order": presenters.present_for_rider(active, user.pk) if active else None,
    }


def _pickup_distance(profile: DeliveryPartner, order: Order) -> int | None:
    """Straight-line metres from the rider's last GPS fix to the restaurant (None without a fix)."""
    restaurant = presenters.restaurant_point(order.restaurant_snapshot)
    if profile.location is None or restaurant is None:
        return None
    return haversine_m(profile.location, restaurant)


def update_vehicle(user: User, vehicle_type: str, vehicle_number: str | None) -> dict[str, Any]:
    profile = get_or_create_profile(user)
    RiderVehicle.objects.update_or_create(
        partner=profile,
        defaults={
            "vehicle_type": vehicle_type,
            "vehicle_number": (vehicle_number or "").strip().upper(),
        },
    )
    profile.save(update_fields=["updated_at"])
    return profile_json(DeliveryPartner.objects.select_related("vehicle").get(pk=profile.pk))


def set_availability(
    user: User, is_online: bool, latitude: float | None, longitude: float | None
) -> dict[str, Any]:
    profile = get_or_create_profile(user)
    if is_online:
        if settings.RIDER_KYC_REQUIRED and profile.verification_status != V.APPROVED:
            raise ApiError(
                403,
                "BiteBox is still verifying your documents. You can go online once approved.",
                code="RIDER_NOT_VERIFIED",
            )
        if vehicle_of(profile) is None:
            raise ApiError.bad_request("Add your vehicle details before going online")
        if latitude is None or longitude is None:
            raise ApiError.bad_request("Share your location to go online")
        now = timezone.now()
        fields = {
            "location": GeoPoint(lat=latitude, lng=longitude),
            "location_updated_at": now,
            "updated_at": now,
        }
        with transaction.atomic():
            went_online = DeliveryPartner.objects.filter(pk=profile.pk, is_online=False).update(
                is_online=True, **fields
            )
            if went_online:
                log_availability(user.pk, True, AvailabilitySource.RIDER, at=now)
            else:  # already online: just the new position
                DeliveryPartner.objects.filter(pk=profile.pk).update(**fields)
        _offer_waiting_orders()
        return dashboard(user)
    take_offline(
        user,
        profile,
        "Finish your current delivery before going offline",
        source=AvailabilitySource.RIDER,
    )
    return dashboard(user)


def log_availability(
    rider_id: uuid.UUID,
    is_online: bool,
    source: str,
    reason: str | None = None,
    at: datetime | None = None,
) -> None:
    """One availability history row; callers record only real changes (append-only)."""
    RiderAvailabilityLog.objects.create(
        rider_id=rider_id,
        is_online=is_online,
        source=source,
        reason=(reason or "")[:500],
        at=at or timezone.now(),
    )


def take_offline(
    user: User,
    profile: DeliveryPartner | None,
    busy_message: str,
    *,
    source: str = AvailabilitySource.SYSTEM,
    reason: str | None = None,
) -> bool:
    """
    Offline rules shared by the rider, admins and the system: never mid-delivery; an offer is
    passed on. Logs the availability history when the rider was online. Returns whether they were.
    """
    from apps.dispatch.services import decline_offer

    if profile is None:
        return False
    profile.refresh_from_db()
    if profile.active_order_id:
        raise ApiError(409, busy_message, code="DELIVERY_IN_PROGRESS")
    if profile.current_offer_id:
        with contextlib.suppress(ApiError):
            decline_offer(user.pk, profile.current_offer_id)
    now = timezone.now()
    with transaction.atomic():
        went_offline = DeliveryPartner.objects.filter(pk=profile.pk, is_online=True).update(
            is_online=False, current_offer=None, updated_at=now
        )
        if went_offline:
            log_availability(user.pk, False, source, reason, now)
        else:
            DeliveryPartner.objects.filter(pk=profile.pk).update(current_offer=None, updated_at=now)
    return bool(went_offline)


def update_location(user: User, latitude: float, longitude: float) -> dict[str, Any]:
    """A position report from the rider's device (rate limited at the view)."""
    now = timezone.now()
    updated = DeliveryPartner.objects.filter(user=user, is_online=True).update(
        location=GeoPoint(lat=latitude, lng=longitude), location_updated_at=now, updated_at=now
    )
    if not updated:
        raise ApiError(409, "Go online to share your location", code="OFFLINE")
    from apps.tracking.services import on_position, tracked_order_id

    if order_id := tracked_order_id(user.pk):
        on_position(user.pk, order_id, latitude, longitude, None, now)
    return {"location_updated_at": now}


def _offer_waiting_orders() -> None:
    """A rider just became available: give waiting orders a chance straight away."""
    from apps.dispatch.services import dispatch_safely, waiting_orders

    for order in waiting_orders(5):
        if dispatch_safely(order.pk):
            break  # one offer per rider at a time


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------
_PENDING = Q(**{f"{P}verification_status": V.PENDING}) | Q(delivery_partner__isnull=True)
# not_submitted: pending without everything sent; pending: in review (sent, waiting for a decision)
VERIFICATION = {
    V.PENDING: _PENDING & Q(submitted=True),
    **{v: Q(**{f"{P}verification_status": v}) for v in V.values if v != V.PENDING},
    NOT_SUBMITTED: _PENDING & Q(submitted=False),
}
VERIFICATION_VALUES = [*V.values, NOT_SUBMITTED]
ADMIN_FACETS = (
    Facet("verification", values=VERIFICATION_VALUES, cases=VERIFICATION),
    AVAILABILITY_FACET,
    VEHICLE_TYPE_FACET,
    ZONE_FACET,
)


def _admin_riders(query: dict[str, Any]) -> QuerySet[User]:
    """The riders matching the filters (ADMIN_FACETS, `online`, `search`)."""
    users = with_submitted(User.objects.filter(role=Role.DELIVERY))
    if search := (query.get("search") or "").strip():
        users = users.filter(
            Q(name__icontains=search) | Q(email__icontains=search) | Q(phone__icontains=search)
        )
    if query.get("online") is True:
        users = users.filter(delivery_partner__is_online=True)
    return apply_facets(users, query, ADMIN_FACETS)


def admin_list(query: dict[str, Any], page: Page) -> dict[str, Any]:
    users = _admin_riders(query)
    rows, meta = paginate(users.order_by("-created_at"), page)
    profiles = {
        p.user_id: p
        for p in DeliveryPartner.objects.select_related("vehicle", "active_order").filter(
            user__in=rows
        )
    }
    items = []
    for u in rows:
        p = profiles.get(u.pk)
        vehicle = vehicle_of(p) if p else None
        active = p.active_order if p else None
        items.append(
            {
                **user_json(u),
                "vehicle_type": vehicle.vehicle_type if vehicle else None,
                "vehicle_number": (vehicle.vehicle_number or None) if vehicle else None,
                "is_online": p.is_online if p else False,
                "verification_status": p.verification_status if p else V.PENDING,
                "submitted": u.submitted,
                "location_updated_at": p.location_updated_at if p else None,
                "completed_deliveries": p.completed_deliveries if p else 0,
                "rating": rating_json(p) if p else None,
                "active_order": {
                    "id": str(active.pk),
                    "order_number": active.order_number,
                    "status": active.status,
                }
                if active
                else None,
            }
        )
    return with_facets({"items": items, "pagination": meta}, query, _admin_riders, ADMIN_FACETS)


def admin_set_status(
    user_id: uuid.UUID, status: str, reason: str | None
) -> tuple[User, dict[str, Any]]:
    """
    Sets a rider's account status (same rules as /admin/users/:id/status). Any status but active
    takes them offline (not allowed mid-delivery) and signs them out. Returns the user and the
    changes ({} when the status was already that).
    """
    from apps.accounts.admin_services import apply_status

    user = rider_user(user_id)
    return user, apply_status(user, status, reason)


# --- verification ---------------------------------------------------------------------------------


def contact_json(value: dict[str, Any] | None) -> dict[str, Any] | None:
    """The stored emergency contact: {name, phone, relation} (relation null when not given)."""
    if not value:
        return None
    return {
        "name": value["name"],
        "phone": value["phone"],
        "relation": (value.get("relation") or "").strip() or None,
    }


def update_details(user: User, data: dict[str, Any]) -> dict[str, Any]:
    """The rider's own address, and the emergency contact when sent (null removes it)."""
    profile = get_or_create_profile(user)
    profile.address = data["address"]
    fields = ["address", "updated_at"]
    if "emergency_contact" in data:
        profile.emergency_contact = contact_json(data["emergency_contact"])
        fields.append("emergency_contact")
    profile.save(update_fields=fields)
    return profile_json(profile)


def resubmit(user: User) -> dict[str, Any]:
    """The rider fixed what was asked: back to the review queue."""
    profile = get_or_create_profile(user)
    if profile.verification_status not in (V.REJECTED, V.RESUBMISSION_REQUESTED):
        raise ApiError.conflict("Your verification is not waiting for changes")
    profile.verification_status, profile.verification_reason = V.PENDING, ""
    profile.save(update_fields=["verification_status", "verification_reason", "updated_at"])
    notify_admins(
        Permission.RIDERS_MANAGE,
        type="rider.review",
        title=f"Rider resubmitted: {user.name}",
        body="Their documents are ready for another look.",
        link=f"/admin/delivery-partners/{user.pk}",
    )
    return profile_json(profile)


def verification_gaps(user: User, profile: DeliveryPartner) -> list[str]:
    """What stops approval (RIDER_KYC_REQUIRED): documents, bank account, address."""
    if not settings.RIDER_KYC_REQUIRED:
        return []
    return kyc.missing(user) + ([] if profile.address else ["Address"])


def admin_get(user_id: uuid.UUID) -> dict[str, Any]:
    user = rider_user(user_id)
    return {"user": user_json(user), "profile": profile_json(get_or_create_profile(user))}


def admin_set_verification(
    user_id: uuid.UUID, status: str, reason: str, admin: User
) -> dict[str, Any]:
    user = rider_user(user_id)
    profile = get_or_create_profile(user)
    current = profile.verification_status
    if status not in VERIFICATION_TRANSITIONS.get(current, frozenset()):
        raise ApiError.conflict(f"Cannot change a {current} rider to {status}")
    if status != V.APPROVED and not reason:
        raise ApiError.bad_request("A reason is required")
    if status == V.APPROVED and (gaps := verification_gaps(user, profile)):
        raise ApiError.conflict(
            "Finish the verification first: " + ", ".join(gaps), code="KYC_INCOMPLETE"
        )
    with transaction.atomic():
        changed = DeliveryPartner.objects.filter(pk=profile.pk, verification_status=current).update(
            verification_status=status,
            verification_reason=reason if status != V.APPROVED else "",
            verified_at=timezone.now(),
            verified_by=admin,
            updated_at=timezone.now(),
        )
        if not changed:
            raise ApiError.conflict(
                "This rider was updated by someone else. Refresh and try again."
            )
    if status != V.APPROVED:  # no longer allowed online
        with contextlib.suppress(ApiError):
            take_offline(
                user,
                DeliveryPartner.objects.get(pk=profile.pk),
                "",
                reason=VERIFICATION_OFFLINE_REASON[V(status)],
            )
    kind, title, body = VERIFICATION_NOTICE[V(status)]
    notify(
        user.pk,
        type=kind,
        title=title,
        body=f"{body} Reason: {reason}" if reason and status != V.APPROVED else body,
        link="/delivery/verification",
    )
    return admin_get(user_id)
