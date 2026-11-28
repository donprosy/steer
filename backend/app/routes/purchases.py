"""Supplier purchase and receiving endpoints."""

from flask import Blueprint, g, jsonify, request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import db
from app.models import SupplierPurchase
from app.security import require_business_role
from app.services.audit_service import record_audit_event
from app.services.purchase_service import (
    PurchaseInputError,
    add_purchase_payment,
    cancel_purchase,
    create_purchase,
    receive_purchase,
    serialize_purchase,
)

purchases = Blueprint("purchases", __name__)


def error_response(code, message, status):
    return jsonify({"error": {"code": code, "message": message}}), status


def find_purchase(business_id, purchase_id):
    return db.session.scalar(
        select(SupplierPurchase).where(
            SupplierPurchase.id == purchase_id,
            SupplierPurchase.business_id == business_id,
        ).with_for_update()
    )


@purchases.get("/<business_id>/supplier-purchases")
@require_business_role()
def list_purchases(business_id):
    rows = db.session.scalars(
        select(SupplierPurchase)
        .where(SupplierPurchase.business_id == business_id)
        .order_by(SupplierPurchase.purchase_date.desc())
    ).all()
    return jsonify({"purchases": [serialize_purchase(row) for row in rows]})


@purchases.post("/<business_id>/supplier-purchases")
@require_business_role("owner", "manager")
def create_purchase_route(business_id):
    try:
        purchase = create_purchase(business_id, request.get_json(silent=True), g.current_user)
        record_audit_event(
            business_id, g.current_user, "supplier_purchase.created",
            "supplier_purchase", purchase.id,
        )
        db.session.commit()
    except PurchaseInputError as error:
        db.session.rollback()
        return error_response("validation_error", str(error), 400)
    except IntegrityError:
        db.session.rollback()
        return error_response(
            "duplicate_purchase",
            "A purchase with that reference already exists.",
            409,
        )
    return jsonify({"purchase": serialize_purchase(purchase)}), 201


@purchases.get("/<business_id>/supplier-purchases/<purchase_id>")
@require_business_role()
def get_purchase(business_id, purchase_id):
    purchase = find_purchase(business_id, purchase_id)
    if purchase is None:
        return error_response("purchase_not_found", "Supplier purchase not found.", 404)
    return jsonify({"purchase": serialize_purchase(purchase)})


@purchases.post("/<business_id>/supplier-purchases/<purchase_id>/receive")
@require_business_role("owner", "manager")
def receive_purchase_route(business_id, purchase_id):
    purchase = find_purchase(business_id, purchase_id)
    if purchase is None:
        return error_response("purchase_not_found", "Supplier purchase not found.", 404)
    try:
        receive_purchase(purchase, g.current_user)
        record_audit_event(
            business_id, g.current_user, "supplier_purchase.received",
            "supplier_purchase", purchase.id,
        )
        db.session.commit()
    except PurchaseInputError as error:
        db.session.rollback()
        return error_response("validation_error", str(error), 400)
    return jsonify({"purchase": serialize_purchase(purchase)})


@purchases.post("/<business_id>/supplier-purchases/<purchase_id>/payments")
@require_business_role("owner", "manager")
def purchase_payment_route(business_id, purchase_id):
    purchase = find_purchase(business_id, purchase_id)
    if purchase is None:
        return error_response("purchase_not_found", "Supplier purchase not found.", 404)
    try:
        amount = add_purchase_payment(
            purchase, request.get_json(silent=True), g.current_user
        )
        record_audit_event(
            business_id, g.current_user, "supplier_purchase.payment",
            "supplier_purchase", purchase.id,
            new={
                "amount": format(amount, ".2f"),
                "amount_paid": format(purchase.amount_paid, ".2f"),
            },
        )
        db.session.commit()
    except PurchaseInputError as error:
        db.session.rollback()
        return error_response("validation_error", str(error), 400)
    return jsonify({"purchase": serialize_purchase(purchase)})


@purchases.post("/<business_id>/supplier-purchases/<purchase_id>/cancel")
@require_business_role("owner", "manager")
def cancel_purchase_route(business_id, purchase_id):
    purchase = find_purchase(business_id, purchase_id)
    if purchase is None:
        return error_response("purchase_not_found", "Supplier purchase not found.", 404)
    payload = request.get_json(silent=True) or {}
    reason = payload.get("reason")
    try:
        previous = {"status": purchase.status}
        cancel_purchase(purchase, reason, g.current_user)
        record_audit_event(
            business_id, g.current_user, "supplier_purchase.cancelled",
            "supplier_purchase", purchase.id, reason,
            previous=previous,
            new={"status": "cancelled"},
        )
        db.session.commit()
    except PurchaseInputError as error:
        db.session.rollback()
        return error_response("validation_error", str(error), 400)
    return jsonify({"purchase": serialize_purchase(purchase)})
