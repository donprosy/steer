"""add stage 4 purchases invitations recurring expenses and audit

Revision ID: 7b4e1a2c6d91
Revises: 5a1c8d2e9f40
"""

from alembic import op
import sqlalchemy as sa


revision = "7b4e1a2c6d91"
down_revision = "5a1c8d2e9f40"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("expenses") as batch_op:
        batch_op.add_column(sa.Column("is_voided", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("void_reason", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("created_by_id", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("modified_by_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key("fk_expenses_created_by", "users", ["created_by_id"], ["id"], ondelete="SET NULL")
        batch_op.create_foreign_key("fk_expenses_modified_by", "users", ["modified_by_id"], ["id"], ondelete="SET NULL")
    op.create_table(
        "supplier_purchases",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("business_id", sa.String(36), nullable=False),
        sa.Column("supplier_id", sa.String(36), nullable=False),
        sa.Column("created_by_id", sa.String(36), nullable=True),
        sa.Column("reference_number", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("total_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("amount_paid", sa.Numeric(18, 2), nullable=False),
        sa.Column("purchase_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancellation_reason", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('pending', 'partially_paid', 'paid', 'cancelled')", name="ck_supplier_purchase_status"),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("business_id", "reference_number", name="uq_supplier_purchase_business_reference"),
    )
    op.create_index("ix_supplier_purchases_business_date", "supplier_purchases", ["business_id", "purchase_date"])
    op.create_index("ix_supplier_purchases_supplier", "supplier_purchases", ["supplier_id", "purchase_date"])
    op.create_table(
        "supplier_purchase_items",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("purchase_id", sa.String(36), nullable=False),
        sa.Column("product_id", sa.String(36), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 3), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 2), nullable=False),
        sa.Column("line_total", sa.Numeric(18, 2), nullable=False),
        sa.Column("stock_received", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["purchase_id"], ["supplier_purchases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_supplier_purchase_items_purchase", "supplier_purchase_items", ["purchase_id", "created_at"])

    op.create_table(
        "business_invitations",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("business_id", sa.String(36), nullable=False),
        sa.Column("invited_by_id", sa.String(36), nullable=True),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('manager', 'staff')", name="ck_business_invitation_role"),
        sa.CheckConstraint("status IN ('pending', 'accepted', 'revoked', 'expired')", name="ck_business_invitation_status"),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["invited_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("business_id", "email", "status", name="uq_business_invitation_email_status"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_business_invitations_business_status", "business_invitations", ["business_id", "status"])
    op.create_index("ix_business_invitations_email", "business_invitations", ["email"])

    op.create_table(
        "recurring_expenses",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("business_id", sa.String(36), nullable=False),
        sa.Column("created_by_id", sa.String(36), nullable=True),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("payment_method", sa.String(24), nullable=False),
        sa.Column("frequency", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("generation_key", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("frequency IN ('daily', 'weekly', 'monthly', 'yearly')", name="ck_recurring_expense_frequency"),
        sa.CheckConstraint("status IN ('active', 'paused')", name="ck_recurring_expense_status"),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("business_id", "generation_key", name="uq_recurring_expense_generation"),
    )
    op.create_index("ix_recurring_expenses_next_run", "recurring_expenses", ["status", "next_run_at"])

    op.create_table(
        "stage4_audit_events",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("business_id", sa.String(36), nullable=False),
        sa.Column("actor_id", sa.String(36), nullable=True),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("entity_type", sa.String(64), nullable=False),
        sa.Column("entity_id", sa.String(36), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("previous_values", sa.Text(), nullable=True),
        sa.Column("new_values", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_stage4_audit_business_created", "stage4_audit_events", ["business_id", "created_at"])
    op.create_index("ix_stage4_audit_entity", "stage4_audit_events", ["business_id", "entity_type", "entity_id"])


def downgrade():
    with op.batch_alter_table("expenses") as batch_op:
        batch_op.drop_constraint("fk_expenses_modified_by", type="foreignkey")
        batch_op.drop_constraint("fk_expenses_created_by", type="foreignkey")
        batch_op.drop_column("modified_by_id")
        batch_op.drop_column("created_by_id")
        batch_op.drop_column("void_reason")
        batch_op.drop_column("voided_at")
        batch_op.drop_column("is_voided")
    op.drop_index("ix_stage4_audit_entity", table_name="stage4_audit_events")
    op.drop_index("ix_stage4_audit_business_created", table_name="stage4_audit_events")
    op.drop_table("stage4_audit_events")
    op.drop_index("ix_recurring_expenses_next_run", table_name="recurring_expenses")
    op.drop_table("recurring_expenses")
    op.drop_index("ix_business_invitations_email", table_name="business_invitations")
    op.drop_index("ix_business_invitations_business_status", table_name="business_invitations")
    op.drop_table("business_invitations")
    op.drop_index("ix_supplier_purchase_items_purchase", table_name="supplier_purchase_items")
    op.drop_table("supplier_purchase_items")
    op.drop_index("ix_supplier_purchases_supplier", table_name="supplier_purchases")
    op.drop_index("ix_supplier_purchases_business_date", table_name="supplier_purchases")
    op.drop_table("supplier_purchases")
