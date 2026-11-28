"""Helpers for immutable Stage 4 operational audit events."""

import json

from app import db
from app.models import AuditEvent


def record_audit_event(business_id, actor, action, entity_type, entity_id=None, reason=None, previous=None, new=None):
    db.session.add(AuditEvent(
        business_id=business_id,
        actor_id=getattr(actor, "id", None),
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        reason=reason,
        previous_values=json.dumps(previous, default=str) if previous is not None else None,
        new_values=json.dumps(new, default=str) if new is not None else None,
    ))
