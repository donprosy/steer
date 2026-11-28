"""Secure email invitation and membership onboarding."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import text

from app import db


def utc_now():
    return datetime.now(timezone.utc)


class BusinessInvitation(db.Model):
    __tablename__ = "business_invitations"
    __table_args__ = (
        db.CheckConstraint("role IN ('manager', 'staff')", name="ck_business_invitation_role"),
        db.CheckConstraint(
            "status IN ('pending', 'accepted', 'revoked', 'expired')",
            name="ck_business_invitation_status",
        ),
        db.Index("ix_business_invitations_business_status", "business_id", "status"),
        db.Index("ix_business_invitations_email", "email"),
        db.Index(
            "uq_business_invitation_pending_email",
            "business_id",
            "email",
            unique=True,
            sqlite_where=text("status = 'pending'"),
            postgresql_where=text("status = 'pending'"),
        ),
    )

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    business_id = db.Column(db.String(36), db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False)
    invited_by_id = db.Column(db.String(36), db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    email = db.Column(db.String(254), nullable=False)
    role = db.Column(db.String(16), nullable=False, default="staff")
    status = db.Column(db.String(16), nullable=False, default="pending")
    token_hash = db.Column(db.String(64), nullable=False, unique=True)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    accepted_at = db.Column(db.DateTime(timezone=True), nullable=True)
    revoked_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    business = db.relationship("Business")
    invited_by = db.relationship("User")
