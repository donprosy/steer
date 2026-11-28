"""Business-scoped supplier management endpoints."""

from decimal import Decimal

from flask import Blueprint, g, jsonify, request
from sqlalchemy import select

from app import db
from app.models import Supplier, SupplierPurchase
from app.security import require_business_role
from app.services.audit_service import record_audit_event
from app.services.supplier_service import (
    SupplierInputError,
    find_supplier,
    search_suppliers,
    serialize_supplier,
    supplier_balances,
    validate_supplier_input,
)

suppliers = Blueprint("suppliers", __name__)


def error_response(code, message, status):
    return jsonify({"error": {"code": code, "message": message}}), status


def positive_integer(value, field, maximum):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise SupplierInputError(f"{field} must be a positive whole number.")
    if parsed < 1 or parsed > maximum:
        raise SupplierInputError(f"{field} must be between 1 and {maximum}.")
    return parsed


@suppliers.get("/<business_id>/suppliers")
@require_business_role()
def list_suppliers(business_id):
    try:
        search = request.args.get("q", "").strip()
        if len(search) > 100:
            raise SupplierInputError("Search text must be 100 characters or fewer.")
        page = positive_integer(request.args.get("page", "1"), "Page", 1000000)
        per_page = positive_integer(request.args.get("per_page", "25"), "Page size", 100)
        status = request.args.get("status", "active")
        if status not in {"active", "archived", "all"}:
            raise SupplierInputError("Status must be active, archived, or all.")
    except SupplierInputError as error:
        return error_response("validation_error", str(error), 400)
    records, total = search_suppliers(
        business_id, search, page, per_page, status=status
    )
    balances = supplier_balances(business_id, [record.id for record in records])
    return jsonify({
        "suppliers": [
            {
                **serialize_supplier(record),
                "outstanding_balance": format(
                    Decimal(str(balances.get(record.id, 0))).quantize(
                        Decimal("0.01")
                    ),
                    ".2f",
                ),
            }
            for record in records
        ],
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total": total,
            "pages": (total + per_page - 1) // per_page,
        },
    })


@suppliers.post("/<business_id>/suppliers")
@require_business_role("owner", "manager")
def create_supplier(business_id):
    try:
        data = validate_supplier_input(request.get_json(silent=True))
    except SupplierInputError as error:
        return error_response("validation_error", str(error), 400)
    supplier = Supplier(business_id=business_id, **data)
    db.session.add(supplier)
    db.session.commit()
    return jsonify({"supplier": serialize_supplier(supplier)}), 201


@suppliers.get("/<business_id>/suppliers/<supplier_id>")
@require_business_role()
def get_supplier(business_id, supplier_id):
    supplier = find_supplier(business_id, supplier_id)
    if supplier is None:
        return error_response("supplier_not_found", "Supplier not found.", 404)
    purchases = db.session.scalars(
        select(SupplierPurchase)
        .where(
            SupplierPurchase.business_id == business_id,
            SupplierPurchase.supplier_id == supplier_id,
        )
        .order_by(SupplierPurchase.purchase_date.desc())
        .limit(100)
    ).all()
    balance = sum(
        (
            purchase.total_amount - purchase.amount_paid
            for purchase in purchases
            if purchase.status != "cancelled"
        ),
        Decimal("0.00"),
    )
    return jsonify({
        "supplier": serialize_supplier(supplier),
        "outstanding_balance": format(balance, ".2f"),
        "purchase_history": [
            {
                "id": purchase.id,
                "reference_number": purchase.reference_number,
                "purchase_date": purchase.purchase_date.isoformat(),
                "status": purchase.status,
                "total_amount": format(purchase.total_amount, ".2f"),
                "amount_paid": format(purchase.amount_paid, ".2f"),
                "outstanding_balance": format(
                    max(Decimal("0.00"), purchase.total_amount - purchase.amount_paid),
                    ".2f",
                ),
            }
            for purchase in purchases
        ],
    })


@suppliers.patch("/<business_id>/suppliers/<supplier_id>")
@require_business_role("owner", "manager")
def update_supplier(business_id, supplier_id):
    supplier = find_supplier(business_id, supplier_id)
    if supplier is None:
        return error_response("supplier_not_found", "Supplier not found.", 404)
    try:
        data = validate_supplier_input(request.get_json(silent=True), partial=True)
    except SupplierInputError as error:
        return error_response("validation_error", str(error), 400)
    for field, value in data.items():
        setattr(supplier, field, value)
    db.session.commit()
    return jsonify({"supplier": serialize_supplier(supplier)})


@suppliers.delete("/<business_id>/suppliers/<supplier_id>")
@require_business_role("owner", "manager")
def delete_supplier(business_id, supplier_id):
    supplier = find_supplier(business_id, supplier_id)
    if supplier is None:
        return error_response("supplier_not_found", "Supplier not found.", 404)
    if not supplier.is_active:
        return error_response("supplier_archived", "Supplier is already archived.", 409)
    supplier.is_active = False
    record_audit_event(
        business_id,
        g.current_user,
        "supplier.archived",
        "supplier",
        supplier.id,
        previous={"is_active": True},
        new={"is_active": False},
    )
    db.session.commit()
    return jsonify({"message": "Supplier archived."})


@suppliers.post("/<business_id>/suppliers/<supplier_id>/restore")
@require_business_role("owner", "manager")
def restore_supplier(business_id, supplier_id):
    supplier = find_supplier(business_id, supplier_id)
    if supplier is None:
        return error_response("supplier_not_found", "Supplier not found.", 404)
    if supplier.is_active:
        return error_response("supplier_active", "Supplier is already active.", 409)
    supplier.is_active = True
    record_audit_event(
        business_id,
        g.current_user,
        "supplier.restored",
        "supplier",
        supplier.id,
        previous={"is_active": False},
        new={"is_active": True},
    )
    db.session.commit()
    return jsonify({"supplier": serialize_supplier(supplier)})
