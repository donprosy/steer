"""Recurring expense schedules and safe generation."""

import calendar
from datetime import timedelta
from uuid import uuid4

from flask import Blueprint, g, jsonify, request
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select

from app import db
from app.models import Expense, RecurringExpense
from app.security import require_business_role
from app.services.audit_service import record_audit_event
from app.services.auth_service import normalized_datetime, utc_now
from app.services.expense_service import ExpenseInputError, validate_expense_input, serialize_expense

recurring_expenses = Blueprint("recurring_expenses", __name__)


def error_response(code, message, status):
    return jsonify({"error": {"code": code, "message": message}}), status


def next_run(current, frequency, schedule_day=None, schedule_month=None):
    day = schedule_day or current.day
    if frequency == "daily":
        return current + timedelta(days=1)
    if frequency == "weekly":
        return current + timedelta(days=7)
    if frequency == "monthly":
        month = current.month + 1
        year = current.year + (month - 1) // 12
        month = ((month - 1) % 12) + 1
        day = min(day, calendar.monthrange(year, month)[1])
        return current.replace(year=year, month=month, day=day)
    if frequency == "yearly":
        month = schedule_month or current.month
        year = current.year + 1
        day = min(day, calendar.monthrange(year, month)[1])
        return current.replace(year=year, month=month, day=day)
    raise ExpenseInputError("Frequency must be daily, weekly, monthly, or yearly.")


@recurring_expenses.get("/<business_id>/recurring-expenses")
@require_business_role()
def list_recurring(business_id):
    rows = db.session.scalars(
        select(RecurringExpense)
        .where(RecurringExpense.business_id == business_id)
        .order_by(RecurringExpense.next_run_at.asc())
    ).all()
    return jsonify({"recurring_expenses": [{
        "id": row.id,
        "category": row.category,
        "description": row.description,
        "amount": format(row.amount, ".2f"),
        "payment_method": row.payment_method,
        "frequency": row.frequency,
        "status": row.status,
        "next_run_at": row.next_run_at.isoformat(),
        "schedule_day": row.schedule_day,
        "schedule_month": row.schedule_month,
        "last_generated_at": row.last_generated_at.isoformat() if row.last_generated_at else None,
    } for row in rows]})


@recurring_expenses.post("/<business_id>/recurring-expenses")
@require_business_role("owner", "manager")
def create_recurring(business_id):
    payload = request.get_json(silent=True) or {}
    try:
        data = validate_expense_input({
            "category": payload.get("category"),
            "description": payload.get("description"),
            "amount": payload.get("amount"),
            "payment_method": payload.get("payment_method"),
            "expense_date": payload.get("next_run_at"),
        })
        frequency = payload.get("frequency")
        if frequency not in {"daily", "weekly", "monthly", "yearly"}:
            raise ExpenseInputError("Frequency must be daily, weekly, monthly, or yearly.")
        run_at = data["expense_date"]
        if run_at.tzinfo is None:
            run_at = run_at.replace(tzinfo=utc_now().tzinfo)
        schedule = RecurringExpense(
            business_id=business_id,
            created_by_id=g.current_user.id,
            category=data["category"],
            description=data["description"],
            amount=data["amount"],
            payment_method=data["payment_method"],
            frequency=frequency,
            status="active",
            next_run_at=run_at,
            generation_key=uuid4().hex,
            schedule_day=run_at.day,
            schedule_month=run_at.month,
        )
        db.session.add(schedule)
        record_audit_event(
            business_id, g.current_user, "recurring_expense.created",
            "recurring_expense", schedule.id,
        )
        db.session.commit()
    except ExpenseInputError as error:
        db.session.rollback()
        return error_response("validation_error", str(error), 400)
    return jsonify({"recurring_expense": {
        "id": schedule.id,
        "frequency": schedule.frequency,
        "status": schedule.status,
        "next_run_at": schedule.next_run_at.isoformat(),
    }}), 201


@recurring_expenses.post("/<business_id>/recurring-expenses/<schedule_id>/generate")
@require_business_role("owner", "manager")
def generate_recurring(business_id, schedule_id):
    schedule = db.session.scalar(
        select(RecurringExpense).where(
            RecurringExpense.id == schedule_id,
            RecurringExpense.business_id == business_id,
        ).with_for_update()
    )
    if schedule is None:
        return error_response("recurring_expense_not_found", "Recurring expense not found.", 404)
    next_run_at = normalized_datetime(schedule.next_run_at)
    if schedule.status != "active" or next_run_at > utc_now():
        return jsonify({"message": "No expense is due.", "generated": False}), 202

    due_key = f"{schedule.id}:{schedule.next_run_at.isoformat()}"
    existing = db.session.scalar(
        select(Expense).where(Expense.recurring_key == due_key)
    )
    if existing is None:
        expense = Expense(
            business_id=business_id,
            category=schedule.category,
            description=schedule.description,
            amount=schedule.amount,
            payment_method=schedule.payment_method,
            expense_date=schedule.next_run_at,
            notes=f"Recurring expense: {schedule.description}",
            recurring_key=due_key,
            created_by_id=g.current_user.id,
        )
        db.session.add(expense)
        db.session.flush()
        record_audit_event(
            business_id, g.current_user, "recurring_expense.generated",
            "expense", expense.id,
        )
    schedule.last_generated_at = utc_now()
    schedule.next_run_at = next_run(
        schedule.next_run_at,
        schedule.frequency,
        schedule.schedule_day,
        schedule.schedule_month,
    )
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if db.session.scalar(
            select(Expense.id).where(Expense.recurring_key == due_key)
        ):
            return jsonify({"message": "This occurrence was already generated.", "generated": False}), 202
        raise
    return jsonify({"generated": True, "next_run_at": schedule.next_run_at.isoformat()}), 201


@recurring_expenses.patch("/<business_id>/recurring-expenses/<schedule_id>")
@require_business_role("owner", "manager")
def update_recurring(business_id, schedule_id):
    schedule = db.session.scalar(
        select(RecurringExpense).where(
            RecurringExpense.id == schedule_id,
            RecurringExpense.business_id == business_id,
        )
    )
    if schedule is None:
        return error_response("recurring_expense_not_found", "Recurring expense not found.", 404)
    payload = request.get_json(silent=True) or {}
    if "status" in payload:
        if payload["status"] not in {"active", "paused"}:
            return error_response("validation_error", "Status must be active or paused.", 400)
        schedule.status = payload["status"]
    record_audit_event(
        business_id, g.current_user, "recurring_expense.updated",
        "recurring_expense", schedule.id,
    )
    db.session.commit()
    return jsonify({"message": "Recurring expense updated."})
