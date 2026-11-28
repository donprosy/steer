"""Business-owned supplier records."""

import uuid
from datetime import datetime, timezone

from app import db


def utc_now():
    return datetime.now(timezone.utc)


class Supplier(db.Model):
    __tablename__ = "suppliers"
    __table_args__ = (
        db.CheckConstraint("length(trim(full_name)) > 0", name="ck_supplier_full_name"),
        db.Index("ix_suppliers_business_created", "business_id", "created_at"),
        db.Index("ix_suppliers_business_name", "business_id", "full_name"),
    )

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    business_id = db.Column(
        db.String(36),
        db.ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
    )
    full_name = db.Column(db.String(160), nullable=False)
    company_name = db.Column(db.String(160), nullable=True)
    phone = db.Column(db.String(32), nullable=True)
    email = db.Column(db.String(254), nullable=True)
    address = db.Column(db.String(500), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    business = db.relationship("Business", back_populates="suppliers")
    purchases = db.relationship("SupplierPurchase", back_populates="supplier")
