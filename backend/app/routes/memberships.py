"""Owner-managed business membership invitations and role administration."""

import hashlib
import secrets
from datetime import timedelta
from urllib.parse import quote

from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import db
from app.models import Business, BusinessInvitation, BusinessMembership, User
from app.security import require_business_role
from app.security import require_auth
from app.services.audit_service import record_audit_event
from app.services.auth_service import (
    normalized_datetime,
    normalize_email,
    AccountInputError,
    utc_now,
)
from app.services.email_service import EmailDeliveryError, send_business_invitation_email

memberships = Blueprint("memberships", __name__)


def error_response(code, message, status):
    return jsonify({"error": {"code": code, "message": message}}), status


@memberships.get("/<business_id>/members")
@require_business_role()
def list_members(business_id):
    rows = db.session.scalars(
        select(BusinessMembership)
        .where(BusinessMembership.business_id == business_id)
        .order_by(BusinessMembership.status.asc())
    ).all()
    invitations = db.session.scalars(
        select(BusinessInvitation)
        .where(BusinessInvitation.business_id == business_id)
        .order_by(BusinessInvitation.created_at.desc())
    ).all()
    owner = g.current_membership.role == "owner"
    return jsonify({
        "members": [{
            "id": row.id,
            "user_id": row.user_id,
            "name": row.user.display_name,
            "email": row.user.email,
            "role": row.role,
            "status": (
                "expired"
                if row.status == "pending"
                and normalized_datetime(row.expires_at) <= utc_now()
                else row.status
            ),
        } for row in rows],
        "invitations": [{
            "id": row.id,
            "email": row.email,
            "role": row.role,
            "status": row.status,
            "expires_at": row.expires_at.isoformat(),
            "created_at": row.created_at.isoformat(),
        } for row in invitations] if owner else [],
    })


@memberships.post("/<business_id>/members/invitations")
@require_business_role("owner")
def create_invitation(business_id):
    payload = request.get_json(silent=True) or {}
    try:
        email = normalize_email(payload.get("email"))
    except AccountInputError as error:
        return error_response("validation_error", str(error), 400)
    role = payload.get("role")
    if role not in {"manager", "staff"}:
        return error_response("validation_error", "Invitation role must be manager or staff.", 400)

    existing = db.session.scalar(
        select(BusinessMembership).join(User).where(
            BusinessMembership.business_id == business_id,
            User.email == email,
            BusinessMembership.status == "active",
        )
    )
    if existing is not None:
        return error_response("already_member", "This user is already an active member.", 409)

    active_invitation = db.session.scalar(
        select(BusinessInvitation).where(
            BusinessInvitation.business_id == business_id,
            BusinessInvitation.email == email,
            BusinessInvitation.status == "pending",
        )
    )
    if active_invitation is not None:
        if normalized_datetime(active_invitation.expires_at) > utc_now():
            return error_response("invitation_pending", "A pending invitation already exists.", 409)
        active_invitation.status = "expired"
        record_audit_event(
            business_id,
            g.current_user,
            "membership.invitation_expired",
            "invitation",
            active_invitation.id,
        )

    raw_token = secrets.token_urlsafe(32)
    invitation = BusinessInvitation(
        business_id=business_id,
        invited_by_id=g.current_user.id,
        email=email,
        role=role,
        status="pending",
        token_hash=hashlib.sha256(raw_token.encode("ascii")).hexdigest(),
        expires_at=utc_now() + timedelta(days=7),
    )
    db.session.add(invitation)
    db.session.flush()
    record_audit_event(
        business_id, g.current_user, "membership.invitation_created",
        "invitation", invitation.id, new={"email": email, "role": role},
    )
    acceptance_url = (
        f"{current_app.config['PUBLIC_APP_URL'].rstrip('/')}"
        f"/accept-invitation?token={quote(raw_token)}"
    )
    try:
        send_business_invitation_email(
            email, _business_name(business_id), role, acceptance_url
        )
        db.session.commit()
    except EmailDeliveryError:
        db.session.rollback()
        return error_response(
            "invitation_delivery_failed",
            "The invitation could not be delivered. Please try again.",
            503,
        )
    except IntegrityError:
        db.session.rollback()
        return error_response(
            "invitation_pending",
            "A pending invitation already exists.",
            409,
        )
    return jsonify({
        "invitation": {"id": invitation.id, "email": email, "role": role, "status": "pending"},
    }), 201


@memberships.post("/<business_id>/members/invitations/<invitation_id>/resend")
@require_business_role("owner")
def resend_invitation(business_id, invitation_id):
    invitation = db.session.scalar(
        select(BusinessInvitation).where(
            BusinessInvitation.id == invitation_id,
            BusinessInvitation.business_id == business_id,
        )
    )
    if invitation is None:
        return error_response("invitation_not_found", "Invitation not found.", 404)
    if invitation.status != "pending":
        return error_response("invitation_not_pending", "Only pending invitations can be resent.", 400)
    if normalized_datetime(invitation.expires_at) <= utc_now():
        invitation.status = "expired"
        db.session.commit()
        return error_response("invitation_expired", "This invitation has expired.", 400)
    raw_token = secrets.token_urlsafe(32)
    invitation.token_hash = hashlib.sha256(raw_token.encode("ascii")).hexdigest()
    invitation.expires_at = utc_now() + timedelta(days=7)
    record_audit_event(
        business_id, g.current_user, "membership.invitation_resent",
        "invitation", invitation.id,
    )
    acceptance_url = (
        f"{current_app.config['PUBLIC_APP_URL'].rstrip('/')}"
        f"/accept-invitation?token={quote(raw_token)}"
    )
    try:
        send_business_invitation_email(
            invitation.email,
            _business_name(business_id),
            invitation.role,
            acceptance_url,
        )
        db.session.commit()
    except EmailDeliveryError:
        db.session.rollback()
        return error_response(
            "invitation_delivery_failed",
            "The invitation could not be delivered. Please try again.",
            503,
        )
    return jsonify({
        "invitation": {
            "id": invitation.id,
            "email": invitation.email,
            "role": invitation.role,
            "status": "pending",
        },
    })


@memberships.post("/invitations/accept")
@require_auth
def accept_invitation():
    payload = request.get_json(silent=True) or {}
    raw_token = payload.get("token")
    if not isinstance(raw_token, str) or not raw_token:
        return error_response("validation_error", "A valid invitation token is required.", 400)
    token_hash = hashlib.sha256(raw_token.encode("ascii")).hexdigest()
    invitation = db.session.scalar(
        select(BusinessInvitation).where(
            BusinessInvitation.token_hash == token_hash,
            BusinessInvitation.status == "pending",
        ).with_for_update()
    )
    if invitation is None:
        return error_response("invitation_invalid", "Invitation is invalid or no longer pending.", 400)
    if normalized_datetime(invitation.expires_at) <= utc_now():
        invitation.status = "expired"
        db.session.commit()
        return error_response("invitation_expired", "Invitation has expired.", 400)
    if invitation.email.lower() != g.current_user.email.lower():
        return error_response("invitation_forbidden", "This invitation belongs to another account.", 403)
    existing = db.session.scalar(
        select(BusinessMembership).where(
            BusinessMembership.business_id == invitation.business_id,
            BusinessMembership.user_id == g.current_user.id,
        )
    )
    previous_membership = (
        {"role": existing.role, "status": existing.status}
        if existing is not None
        else None
    )
    if existing is not None:
        existing.role = invitation.role
        existing.status = "active"
    else:
        db.session.add(BusinessMembership(
            business_id=invitation.business_id,
            user_id=g.current_user.id,
            role=invitation.role,
            status="active",
        ))
    invitation.status = "accepted"
    invitation.accepted_at = utc_now()
    record_audit_event(
        invitation.business_id,
        g.current_user,
        "membership.invitation_accepted",
        "invitation",
        invitation.id,
        new={"role": invitation.role},
    )
    if existing is not None:
        record_audit_event(
            invitation.business_id,
            g.current_user,
            "membership.activated_by_invitation",
            "membership",
            existing.id,
            previous=previous_membership,
            new={"role": invitation.role, "status": "active"},
        )
    db.session.commit()
    return jsonify({"message": "Invitation accepted.", "business_id": invitation.business_id})


@memberships.post("/<business_id>/members/invitations/<invitation_id>/revoke")
@require_business_role("owner")
def revoke_invitation(business_id, invitation_id):
    invitation = db.session.scalar(
        select(BusinessInvitation).where(
            BusinessInvitation.id == invitation_id,
            BusinessInvitation.business_id == business_id,
        )
    )
    if invitation is None:
        return error_response("invitation_not_found", "Invitation not found.", 404)
    if invitation.status != "pending":
        return error_response("invitation_not_pending", "Only pending invitations can be revoked.", 400)
    invitation.status = "revoked"
    invitation.revoked_at = utc_now()
    record_audit_event(
        business_id, g.current_user, "membership.invitation_revoked",
        "invitation", invitation.id,
    )
    db.session.commit()
    return jsonify({"message": "Invitation revoked."})


@memberships.patch("/<business_id>/members/<membership_id>")
@require_business_role("owner")
def update_membership(business_id, membership_id):
    membership = db.session.scalar(
        select(BusinessMembership).where(
            BusinessMembership.id == membership_id,
            BusinessMembership.business_id == business_id,
        )
    )
    if membership is None:
        return error_response("member_not_found", "Member not found.", 404)
    if membership.role == "owner":
        return error_response("owner_access_protected", "Business owner membership cannot be changed.", 400)
    if membership.user_id == g.current_user.id:
        return error_response("owner_access_protected", "Your final owner membership cannot be changed.", 400)
    payload = request.get_json(silent=True) or {}
    role = payload.get("role")
    status = payload.get("status")
    if role is None and status is None:
        return error_response("validation_error", "Provide a role or status to update.", 400)
    previous = {"role": membership.role, "status": membership.status}
    if role is not None:
        if role not in {"manager", "staff"}:
            return error_response("validation_error", "Member role must be manager or staff.", 400)
        membership.role = role
    if status is not None:
        if status not in {"active", "suspended"}:
            return error_response("validation_error", "Member status must be active or suspended.", 400)
        membership.status = status
    record_audit_event(
        business_id, g.current_user, "membership.changed",
        "membership", membership.id,
        previous=previous,
        new={"role": membership.role, "status": membership.status},
    )
    db.session.commit()
    return jsonify({"member": {
        "id": membership.id,
        "user_id": membership.user_id,
        "role": membership.role,
        "status": membership.status,
    }})


def _business_name(business_id):
    business = db.session.get(Business, business_id)
    return business.name if business else "a STEER business"
