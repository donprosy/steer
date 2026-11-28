"""Simple recurring operating expense schedules."""

import uuid
from datetime import datetime, timezone

from app import db


def utc_now():
    return datetime.now(timezone.utc)


class RecurringExpense(db.Model):
    __tablename__ = "recurring_expenses"
    __table_args__ = (
        db.CheckConstraint(
            "frequency IN ('daily', 'weekly', 'monthly', 'yearly')",
            name="ck_recurring_expense_frequency",
        ),
        db.CheckConstraint(
            "status IN ('active', 'paused')",
            name="ck_recurring_expense_status",
        ),
        db.UniqueConstraint(
            "business_id", "generation_key",
            name="uq_recurring_expense_generation",
        ),
        db.Index("ix_recurring_expenses_next_run", "status", "next_run_at"),
    )

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    business_id = db.Column(db.String(36), db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False)
    created_by_id = db.Column(db.String(36), db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    category = db.Column(db.String(80), nullable=False)
    description = db.Column(db.String(255), nullable=False)
    amount = db.Column(db.Numeric(18, 2), nullable=False)
    payment_method = db.Column(db.String(24), nullable=False, default="cash")
    frequency = db.Column(db.String(16), nullable=False)
    status = db.Column(db.String(16), nullable=False, default="active")
    next_run_at = db.Column(db.DateTime(timezone=True), nullable=False)
    schedule_day = db.Column(db.Integer, nullable=True)
    schedule_month = db.Column(db.Integer, nullable=True)
    last_generated_at = db.Column(db.DateTime(timezone=True), nullable=True)
    generation_key = db.Column(db.String(128), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
