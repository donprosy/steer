"""Read-only Stage 4 operational audit history."""

from flask import Blueprint, jsonify
from sqlalchemy import select

from app import db
from app.models import AuditEvent
from app.security import require_business_role

stage4_audit = Blueprint("stage4_audit", __name__)


@stage4_audit.get("/<business_id>/audit-events")
@require_business_role("owner", "manager")
def list_audit_events(business_id):
    rows = db.session.scalars(
        select(AuditEvent)
        .where(AuditEvent.business_id == business_id)
        .order_by(AuditEvent.created_at.desc())
        .limit(500)
    ).all()
    return jsonify({"audit_events": [{
        "id": row.id,
        "actor_id": row.actor_id,
        "action": row.action,
        "entity_type": row.entity_type,
        "entity_id": row.entity_id,
        "reason": row.reason,
        "previous_values": row.previous_values,
        "new_values": row.new_values,
        "created_at": row.created_at.isoformat(),
    } for row in rows]})
