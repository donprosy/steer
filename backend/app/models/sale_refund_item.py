"""Quantities physically returned to inventory for a sale refund."""

import uuid
from datetime import datetime, timezone

from app import db


def utc_now():
    return datetime.now(timezone.utc)


class SaleRefundItem(db.Model):
    __tablename__ = "sale_refund_items"
    __table_args__ = (
        db.CheckConstraint("quantity > 0", name="ck_sale_refund_item_quantity"),
        db.UniqueConstraint(
            "payment_id",
            "sale_item_id",
            name="uq_sale_refund_item_payment_line",
        ),
    )

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    payment_id = db.Column(
        db.String(36), db.ForeignKey("payments.id", ondelete="CASCADE"), nullable=False
    )
    sale_item_id = db.Column(
        db.String(36),
        db.ForeignKey("sale_items.id", ondelete="RESTRICT"),
        nullable=False,
    )
    quantity = db.Column(db.Numeric(18, 3), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)

    payment = db.relationship("Payment", back_populates="returned_items")
    sale_item = db.relationship("SaleItem")
