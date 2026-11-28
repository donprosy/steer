"""add supplier records

Revision ID: 5a1c8d2e9f40
Revises: d5f61b0a2c44
Create Date: 2026-11-25
"""

from alembic import op
import sqlalchemy as sa


revision = "5a1c8d2e9f40"
down_revision = "d5f61b0a2c44"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "suppliers",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("business_id", sa.String(length=36), nullable=False),
        sa.Column("full_name", sa.String(length=160), nullable=False),
        sa.Column("company_name", sa.String(length=160), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("address", sa.String(length=500), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("length(trim(full_name)) > 0", name="ck_supplier_full_name"),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_suppliers_business_created", "suppliers", ["business_id", "created_at"])
    op.create_index("ix_suppliers_business_name", "suppliers", ["business_id", "full_name"])


def downgrade():
    op.drop_index("ix_suppliers_business_name", table_name="suppliers")
    op.drop_index("ix_suppliers_business_created", table_name="suppliers")
    op.drop_table("suppliers")
