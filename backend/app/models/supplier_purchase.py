"""Supplier purchase records and purchase line items."""

import uuid
from datetime import datetime, timezone

from app import db


def utc_now():
    return datetime.now(timezone.utc)


class SupplierPurchase(db.Model):
    __tablename__ = "supplier_purchases"
    __table_args__ = (
        db.CheckConstraint(
            "status IN ('pending', 'partially_paid', 'paid', 'cancelled')",
            name="ck_supplier_purchase_status",
        ),
        db.UniqueConstraint(
            "business_id", "reference_number",
            name="uq_supplier_purchase_business_reference",
        ),
        db.Index("ix_supplier_purchases_business_date", "business_id", "purchase_date"),
        db.Index("ix_supplier_purchases_supplier", "supplier_id", "purchase_date"),
    )

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    business_id = db.Column(db.String(36), db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False)
    supplier_id = db.Column(db.String(36), db.ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False)
    created_by_id = db.Column(db.String(36), db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reference_number = db.Column(db.String(64), nullable=False)
    status = db.Column(db.String(24), nullable=False, default="pending")
    total_amount = db.Column(db.Numeric(18, 2), nullable=False, default=0)
    amount_paid = db.Column(db.Numeric(18, 2), nullable=False, default=0)
    purchase_date = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    received_at = db.Column(db.DateTime(timezone=True), nullable=True)
    cancelled_at = db.Column(db.DateTime(timezone=True), nullable=True)
    cancellation_reason = db.Column(db.Text, nullable=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    business = db.relationship("Business", back_populates="supplier_purchases")
    supplier = db.relationship("Supplier", back_populates="purchases")
    created_by = db.relationship("User")
    payments = db.relationship(
        "SupplierPurchasePayment",
        back_populates="purchase",
        cascade="all, delete-orphan",
        order_by="SupplierPurchasePayment.paid_at",
    )
    items = db.relationship(
        "SupplierPurchaseItem",
        back_populates="purchase",
        cascade="all, delete-orphan",
    )


class SupplierPurchaseItem(db.Model):
    __tablename__ = "supplier_purchase_items"
    __table_args__ = (
        db.Index("ix_supplier_purchase_items_purchase", "purchase_id", "created_at"),
    )

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    purchase_id = db.Column(db.String(36), db.ForeignKey("supplier_purchases.id", ondelete="CASCADE"), nullable=False)
    product_id = db.Column(db.String(36), db.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    quantity = db.Column(db.Numeric(18, 3), nullable=False)
    unit_cost = db.Column(db.Numeric(18, 2), nullable=False)
    line_total = db.Column(db.Numeric(18, 2), nullable=False)
    stock_received = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)

    purchase = db.relationship("SupplierPurchase", back_populates="items")
    product = db.relationship("Product")


class SupplierPurchasePayment(db.Model):
    __tablename__ = "supplier_purchase_payments"
    __table_args__ = (
        db.CheckConstraint(
            "payment_method IN ('cash', 'bank_transfer', 'pos', 'other')",
            name="ck_supplier_purchase_payment_method",
        ),
        db.CheckConstraint("amount > 0", name="ck_supplier_purchase_payment_amount"),
        db.Index(
            "ix_supplier_purchase_payments_business_date",
            "business_id",
            "paid_at",
        ),
    )

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    business_id = db.Column(
        db.String(36), db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    purchase_id = db.Column(
        db.String(36),
        db.ForeignKey("supplier_purchases.id", ondelete="CASCADE"),
        nullable=False,
    )
    paid_by_id = db.Column(
        db.String(36), db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    amount = db.Column(db.Numeric(18, 2), nullable=False)
    payment_method = db.Column(db.String(24), nullable=False, default="cash")
    paid_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)

    purchase = db.relationship("SupplierPurchase", back_populates="payments")
    paid_by = db.relationship("User")
