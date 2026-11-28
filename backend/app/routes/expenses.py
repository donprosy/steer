"""Expense management endpoints."""

from datetime import datetime
import logging

from flask import Blueprint, g, jsonify, request

from app import db
from app.models import Expense
from app.security import require_business_role
from app.services.date_range import parse_date_range
from app.services.expense_service import (
    ExpenseInputError,
    search_expenses,
    serialize_expense,
    validate_expense_input,
)
from app.services.audit_service import record_audit_event
from app.services.auth_service import utc_now

expenses = Blueprint("expenses", __name__)
logger = logging.getLogger(__name__)


def error_response(code, message, status):
    return jsonify({"error": {"code": code, "message": message}}), status


def _request_payload():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise ExpenseInputError("A JSON request body is required.")
    return payload


@expenses.get("/<business_id>/expenses")
@require_business_role()
def list_expenses(business_id):
    try:
        search = request.args.get("q", "").strip()
        if len(search) > 100:
            raise ValueError
        page = int(request.args.get("page", "1"))
        per_page = int(request.args.get("per_page", "25"))
        if page < 1 or page > 1000000 or per_page < 1 or per_page > 100:
            raise ValueError
        start_date_raw = request.args.get("start_date")
        end_date_raw = request.args.get("end_date")
        if request.args.get("range"):
            start_date, end_date = parse_date_range(request.args)
        else:
            start_date = datetime.fromisoformat(start_date_raw.replace("Z", "+00:00")) if start_date_raw else None
            end_date = datetime.fromisoformat(end_date_raw.replace("Z", "+00:00")) if end_date_raw else None
        if start_date and end_date and start_date > end_date:
            return error_response("validation_error", "start_date must be earlier than or equal to end_date.", 400)
    except (AttributeError, ValueError):
        return error_response("validation_error", "Provide valid pagination and ISO 8601 date values.", 400)

    rows, total = search_expenses(
        business_id,
        search,
        page,
        per_page,
        start_date=start_date,
        end_date=end_date,
    )
    return jsonify({
        "expenses": [serialize_expense(expense) for expense in rows],
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total": total,
            "pages": max(1, (total + per_page - 1) // per_page) if total else 0,
        },
    })


@expenses.post("/<business_id>/expenses")
@require_business_role("owner", "manager", "staff")
def create_expense(business_id):
    try:
        data = validate_expense_input(_request_payload())
        expense = Expense(business_id=business_id, **data)
        expense.created_by_id = g.current_user.id
        db.session.add(expense)
        record_audit_event(business_id, g.current_user, "expense.created", "expense")
        db.session.commit()
    except ExpenseInputError as exc:
        db.session.rollback()
        return error_response("validation_error", str(exc), 400)
    except Exception:
        logger.exception("Unexpected error creating expense for business %s", business_id)
        db.session.rollback()
        return error_response("expense_failed", "The expense could not be recorded.", 500)
    return jsonify({"expense": serialize_expense(expense)}), 201


@expenses.patch("/<business_id>/expenses/<expense_id>")
@require_business_role("owner", "manager")
def update_expense(business_id, expense_id):
    expense = db.session.get(Expense, expense_id)
    if expense is None or expense.business_id != business_id:
        return error_response("expense_not_found", "Expense not found.", 404)
    try:
        data = validate_expense_input(_request_payload(), partial=True)
        previous = {
            "category": expense.category,
            "description": expense.description,
            "amount": str(expense.amount),
        }
        for field, value in data.items():
            setattr(expense, field, value)
        expense.modified_by_id = g.current_user.id
        record_audit_event(
            business_id, g.current_user, "expense.updated", "expense", expense.id,
            previous=previous,
            new={field: str(value) for field, value in data.items()},
        )
        db.session.commit()
    except ExpenseInputError as exc:
        db.session.rollback()
        return error_response("validation_error", str(exc), 400)
    return jsonify({"expense": serialize_expense(expense)})


@expenses.delete("/<business_id>/expenses/<expense_id>")
@require_business_role("owner", "manager")
def delete_expense(business_id, expense_id):
    expense = db.session.get(Expense, expense_id)
    if expense is None or expense.business_id != business_id:
        return error_response("expense_not_found", "Expense not found.", 404)
    payload = _request_payload()
    reason = payload.get("reason") if isinstance(payload, dict) else None
    if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 500:
        return error_response(
            "validation_error",
            "A void reason between 1 and 500 characters is required.",
            400,
        )
    expense.is_voided = True
    expense.voided_at = utc_now()
    expense.void_reason = reason.strip()
    expense.modified_by_id = g.current_user.id
    expense.voided_by_id = g.current_user.id
    record_audit_event(
        business_id, g.current_user, "expense.voided", "expense", expense.id,
        reason=expense.void_reason,
        previous={"is_voided": False},
        new={"is_voided": True},
    )
    db.session.commit()
    return jsonify({"message": "Expense voided."})
