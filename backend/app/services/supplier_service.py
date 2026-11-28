"""Validation and queries for tenant-owned supplier records."""

from sqlalchemy import func, select

from app import db
from app.models import Supplier, SupplierPurchase


class SupplierInputError(ValueError):
    pass


def _text(value, field, maximum, required=False):
    if value is None:
        if required:
            raise SupplierInputError(f"{field} is required.")
        return None
    if not isinstance(value, str):
        raise SupplierInputError(f"{field} must be text.")
    value = value.strip()
    if required and not value:
        raise SupplierInputError(f"{field} is required.")
    if len(value) > maximum:
        raise SupplierInputError(f"{field} must be {maximum} characters or fewer.")
    return value or None


def validate_supplier_input(payload, partial=False):
    if not isinstance(payload, dict):
        raise SupplierInputError("A JSON request body is required.")
    fields = {
        "full_name": (160, True),
        "company_name": (160, False),
        "phone": (32, False),
        "email": (254, False),
        "address": (500, False),
        "notes": (2000, False),
    }
    data = {}
    for field, (maximum, required) in fields.items():
        if partial and field not in payload:
            continue
        data[field] = _text(payload.get(field), field.replace("_", " ").title(), maximum, required)
    if "email" in data and data["email"]:
        from email_validator import EmailNotValidError, validate_email
        try:
            data["email"] = validate_email(data["email"], check_deliverability=False).normalized.lower()
        except EmailNotValidError as error:
            raise SupplierInputError("Enter a valid email address.") from error
    return data


def find_supplier(business_id, supplier_id):
    return db.session.scalar(
        select(Supplier).where(
            Supplier.id == supplier_id,
            Supplier.business_id == business_id,
        )
    )


def search_suppliers(business_id, search, page, per_page, status="active"):
    statement = select(Supplier).where(Supplier.business_id == business_id)
    if status == "active":
        statement = statement.where(Supplier.is_active.is_(True))
    elif status == "archived":
        statement = statement.where(Supplier.is_active.is_(False))
    if search:
        from sqlalchemy import or_
        pattern = f"%{search}%"
        statement = statement.where(
            or_(
                Supplier.full_name.ilike(pattern),
                Supplier.company_name.ilike(pattern),
                Supplier.phone.ilike(pattern),
                Supplier.email.ilike(pattern),
            )
        )
    statement = statement.order_by(Supplier.full_name.asc())
    total = db.session.scalar(
        select(db.func.count()).select_from(statement.subquery())
    )
    records = db.session.scalars(
        statement.offset((page - 1) * per_page).limit(per_page)
    ).all()
    return records, total


def supplier_balances(business_id, supplier_ids):
    if not supplier_ids:
        return {}
    rows = db.session.execute(
        select(
            SupplierPurchase.supplier_id,
            func.sum(SupplierPurchase.total_amount - SupplierPurchase.amount_paid),
        )
        .where(
            SupplierPurchase.business_id == business_id,
            SupplierPurchase.supplier_id.in_(supplier_ids),
            SupplierPurchase.status != "cancelled",
        )
        .group_by(SupplierPurchase.supplier_id)
    ).all()
    return {supplier_id: amount or 0 for supplier_id, amount in rows}


def serialize_supplier(supplier):
    return {
        "id": supplier.id,
        "business_id": supplier.business_id,
        "full_name": supplier.full_name,
        "company_name": supplier.company_name,
        "phone": supplier.phone,
        "email": supplier.email,
        "address": supplier.address,
        "notes": supplier.notes,
        "is_active": supplier.is_active,
        "created_at": supplier.created_at.isoformat(),
        "updated_at": supplier.updated_at.isoformat(),
    }
