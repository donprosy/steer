"""Immutable Stage 4 operational audit history."""

import uuid
from datetime import datetime, timezone

from app import db


def utc_now():
    return datetime.now(timezone.utc)


class AuditEvent(db.Model):
    __tablename__ = "stage4_audit_events"
    __table_args__ = (
        db.Index("ix_stage4_audit_business_created", "business_id", "created_at"),
        db.Index("ix_stage4_audit_entity", "business_id", "entity_type", "entity_id"),
    )

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    business_id = db.Column(db.String(36), db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False)
    actor_id = db.Column(db.String(36), db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action = db.Column(db.String(64), nullable=False)
    entity_type = db.Column(db.String(64), nullable=False)
    entity_id = db.Column(db.String(36), nullable=True)
    reason = db.Column(db.Text, nullable=True)
    previous_values = db.Column(db.Text, nullable=True)
    new_values = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)

    business = db.relationship("Business")
    actor = db.relationship("User")
