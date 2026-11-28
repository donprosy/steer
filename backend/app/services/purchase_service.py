"""Supplier purchase validation and stock/payment transactions."""

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from uuid import uuid4

from sqlalchemy import select

from app import db
from app.models import (
    InventoryMovement,
    Product,
    Supplier,
    SupplierPurchase,
    SupplierPurchaseItem,
    SupplierPurchasePayment,
)


class PurchaseInputError(ValueError):
    pass


def decimal_value(value, field, places=2):
    try:
        number = Decimal(str(value).strip()) if value is not None else Decimal("0")
    except (InvalidOperation, AttributeError):
        raise PurchaseInputError(f"Enter a valid {field}.")
    if not number.is_finite() or number < 0:
        raise PurchaseInputError(f"Enter a valid {field}.")
    return number.quantize(Decimal("1").scaleb(-places))


def parse_datetime(value):
    if value in (None, ""):
        return datetime.now(timezone.utc)
    if not isinstance(value, str):
        raise PurchaseInputError("Purchase date must be an ISO 8601 date string.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise PurchaseInputError("Purchase date must be an ISO 8601 date string.") from error
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def sync_status(purchase):
    if purchase.status == "cancelled":
        return
    if purchase.amount_paid >= purchase.total_amount and purchase.total_amount > 0:
        purchase.status = "paid"
    elif purchase.amount_paid > 0:
        purchase.status = "partially_paid"
    else:
        purchase.status = "pending"


def create_purchase(business_id, payload, user):
    if not isinstance(payload, dict):
        raise PurchaseInputError("A JSON request body is required.")
    supplier_id = payload.get("supplier_id")
    supplier = db.session.scalar(
        select(Supplier).where(
            Supplier.id == supplier_id,
            Supplier.business_id == business_id,
            Supplier.is_active.is_(True),
        )
    )
    if supplier is None:
        raise PurchaseInputError("Supplier not found in this business.")
    raw_items = payload.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise PurchaseInputError("At least one purchase item is required.")

    items = []
    total = Decimal("0.00")
    for index, raw in enumerate(raw_items):
        if not isinstance(raw, dict):
            raise PurchaseInputError(f"Purchase item {index + 1} is invalid.")
        product = db.session.scalar(
            select(Product).where(
                Product.id == raw.get("product_id"),
                Product.business_id == business_id,
                Product.is_archived.is_(False),
                Product.type == "product",
            )
        )
        if product is None:
            raise PurchaseInputError(f"Product {index + 1} was not found in this business.")
        quantity = decimal_value(raw.get("quantity"), "quantity", 3)
        cost = decimal_value(raw.get("unit_cost"), "unit purchase price")
        if quantity <= 0:
            raise PurchaseInputError("Purchase quantities must be greater than zero.")
        line_total = (quantity * cost).quantize(Decimal("0.01"))
        items.append((product, quantity, cost, line_total))
        total += line_total

    reference = payload.get("reference_number") or f"STEER-PURCHASE-{uuid4().hex[:8].upper()}"
    if not isinstance(reference, str) or not reference.strip() or len(reference) > 64:
        raise PurchaseInputError("Reference number must be text under 64 characters.")
    reference = reference.strip()
    if db.session.scalar(
        select(SupplierPurchase.id).where(
            SupplierPurchase.business_id == business_id,
            SupplierPurchase.reference_number == reference,
        )
    ):
        raise PurchaseInputError("A purchase with that reference already exists.")

    purchase = SupplierPurchase(
        business_id=business_id,
        supplier_id=supplier.id,
        created_by_id=user.id,
        reference_number=reference,
        status="pending",
        total_amount=total,
        amount_paid=Decimal("0.00"),
        purchase_date=parse_datetime(payload.get("purchase_date")),
        notes=_optional_text(payload.get("notes"), 2000),
    )
    db.session.add(purchase)
    db.session.flush()

    initial_payment = decimal_value(payload.get("initial_payment_amount", 0), "payment amount")
    if initial_payment > total:
        raise PurchaseInputError("Initial payment cannot exceed the purchase total.")
    purchase.amount_paid = initial_payment
    payment_method = _payment_method(
        payload.get("initial_payment_method", "cash")
    )
    if initial_payment > 0:
        db.session.add(SupplierPurchasePayment(
            business_id=business_id,
            purchase_id=purchase.id,
            paid_by_id=user.id,
            amount=initial_payment,
            payment_method=payment_method,
        ))

    for product, quantity, cost, line_total in items:
        purchase_item = SupplierPurchaseItem(
            purchase_id=purchase.id,
            product_id=product.id,
            quantity=quantity,
            unit_cost=cost,
            line_total=line_total,
            stock_received=False,
        )
        db.session.add(purchase_item)
    sync_status(purchase)
    return purchase


def receive_purchase(purchase, user):
    if purchase.status == "cancelled":
        raise PurchaseInputError("A cancelled purchase cannot be received.")
    if purchase.received_at is not None:
        raise PurchaseInputError("This purchase stock has already been received.")
    for item in purchase.items:
        if item.stock_received:
            raise PurchaseInputError("Purchase stock has already been partially or fully received.")
        product = item.product
        product.quantity_on_hand = product.quantity_on_hand + item.quantity
        item.stock_received = True
        db.session.add(InventoryMovement(
            business_id=purchase.business_id,
            product_id=product.id,
            user_id=user.id,
            delta_quantity=item.quantity,
            quantity_after=product.quantity_on_hand,
            unit_cost=item.unit_cost,
            reason="supplier_purchase",
            note=purchase.reference_number,
        ))
    purchase.received_at = datetime.now(timezone.utc)
    return purchase


def add_purchase_payment(purchase, payload, user):
    if purchase.status == "cancelled":
        raise PurchaseInputError("A cancelled purchase cannot accept payments.")
    if not isinstance(payload, dict):
        raise PurchaseInputError("A JSON request body is required.")
    amount = decimal_value(payload.get("amount"), "payment amount")
    if amount <= 0:
        raise PurchaseInputError("Payment amount must be greater than zero.")
    remaining = purchase.total_amount - purchase.amount_paid
    if amount > remaining:
        raise PurchaseInputError("Payment cannot exceed the remaining supplier balance.")
    method = _payment_method(payload.get("payment_method", "cash"))
    purchase.amount_paid += amount
    db.session.add(SupplierPurchasePayment(
        business_id=purchase.business_id,
        purchase_id=purchase.id,
        paid_by_id=user.id,
        amount=amount,
        payment_method=method,
    ))
    sync_status(purchase)
    return amount


def _payment_method(value):
    if value not in {"cash", "bank_transfer", "pos", "other"}:
        raise PurchaseInputError("Unsupported payment method.")
    return value


def cancel_purchase(purchase, reason, user):
    if purchase.status == "cancelled":
        raise PurchaseInputError("This purchase is already cancelled.")
    reason = _optional_text(reason, 500)
    if reason is None:
        raise PurchaseInputError("A cancellation reason is required.")
    if purchase.received_at is not None:
        for item in purchase.items:
            if item.stock_received:
                if item.product.quantity_on_hand < item.quantity:
                    raise PurchaseInputError("Stock reversal would make inventory negative.")
        for item in purchase.items:
            item.product.quantity_on_hand -= item.quantity
            db.session.add(InventoryMovement(
                business_id=purchase.business_id,
                product_id=item.product.id,
                user_id=user.id,
                delta_quantity=-item.quantity,
                quantity_after=item.product.quantity_on_hand,
                unit_cost=item.unit_cost,
                reason="cancelled_supplier_purchase",
                note=reason,
            ))
            item.stock_received = False
    purchase.status = "cancelled"
    purchase.cancelled_at = datetime.now(timezone.utc)
    purchase.cancellation_reason = reason
    return purchase


def _optional_text(value, maximum):
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        raise PurchaseInputError("Text fields must contain text.")
    value = value.strip()
    if len(value) > maximum:
        raise PurchaseInputError(f"Text must be {maximum} characters or fewer.")
    return value or None


def serialize_purchase(purchase):
    outstanding = max(Decimal("0.00"), purchase.total_amount - purchase.amount_paid)
    return {
        "id": purchase.id,
        "business_id": purchase.business_id,
        "supplier_id": purchase.supplier_id,
        "supplier_name": purchase.supplier.full_name if purchase.supplier else None,
        "reference_number": purchase.reference_number,
        "status": purchase.status,
        "total_amount": format(purchase.total_amount, ".2f"),
        "amount_paid": format(purchase.amount_paid, ".2f"),
        "outstanding_balance": format(outstanding, ".2f"),
        "purchase_date": purchase.purchase_date.isoformat(),
        "received_at": purchase.received_at.isoformat() if purchase.received_at else None,
        "cancelled_at": purchase.cancelled_at.isoformat() if purchase.cancelled_at else None,
        "cancellation_reason": purchase.cancellation_reason,
        "notes": purchase.notes,
        "payments": [
            {
                "id": payment.id,
                "amount": format(payment.amount, ".2f"),
                "payment_method": payment.payment_method,
                "paid_at": payment.paid_at.isoformat(),
                "paid_by": (
                    payment.paid_by.display_name if payment.paid_by else None
                ),
            }
            for payment in purchase.payments
        ],
        "items": [{
            "id": item.id,
            "product_id": item.product_id,
            "product_name": item.product.name,
            "quantity": format(item.quantity, "f"),
            "unit_cost": format(item.unit_cost, ".2f"),
            "line_total": format(item.line_total, ".2f"),
            "stock_received": item.stock_received,
        } for item in purchase.items],
    }
