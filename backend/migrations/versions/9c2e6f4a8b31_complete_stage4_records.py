"""complete stage 4 supplier, payment, invitation, and recurrence records

Revision ID: 9c2e6f4a8b31
Revises: 7b4e1a2c6d91
"""

from datetime import datetime

from alembic import op
import sqlalchemy as sa


revision = "9c2e6f4a8b31"
down_revision = "7b4e1a2c6d91"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "suppliers",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column("expenses", sa.Column("recurring_key", sa.String(length=128)))
    op.create_index(
        "uq_expenses_recurring_key",
        "expenses",
        ["recurring_key"],
        unique=True,
    )
    op.add_column(
        "recurring_expenses",
        sa.Column("schedule_day", sa.Integer(), nullable=True),
    )
    op.add_column(
        "recurring_expenses",
        sa.Column("schedule_month", sa.Integer(), nullable=True),
    )

    connection = op.get_bind()
    schedules = connection.execute(
        sa.text("SELECT id, next_run_at FROM recurring_expenses")
    ).all()
    for schedule_id, next_run_at in schedules:
        if isinstance(next_run_at, str):
            next_run_at = datetime.fromisoformat(
                next_run_at.replace("Z", "+00:00")
            )
        connection.execute(
            sa.text(
                "UPDATE recurring_expenses "
                "SET schedule_day = :day, schedule_month = :month WHERE id = :id"
            ),
            {
                "id": schedule_id,
                "day": next_run_at.day,
                "month": next_run_at.month,
            },
        )

    with op.batch_alter_table("business_invitations") as batch_op:
        batch_op.drop_constraint("uq_business_invitation_email_status", type_="unique")
    op.create_index(
        "uq_business_invitation_pending_email",
        "business_invitations",
        ["business_id", "email"],
        unique=True,
        sqlite_where=sa.text("status = 'pending'"),
        postgresql_where=sa.text("status = 'pending'"),
    )

    with op.batch_alter_table("sales") as batch_op:
        batch_op.add_column(sa.Column("created_by_id", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("cancelled_by_id", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("cancellation_reason", sa.Text(), nullable=True))
        batch_op.create_foreign_key(
            "fk_sales_created_by", "users", ["created_by_id"], ["id"], ondelete="SET NULL"
        )
        batch_op.create_foreign_key(
            "fk_sales_cancelled_by", "users", ["cancelled_by_id"], ["id"], ondelete="SET NULL"
        )
    with op.batch_alter_table("payments") as batch_op:
        batch_op.add_column(sa.Column("created_by_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key(
            "fk_payments_created_by", "users", ["created_by_id"], ["id"], ondelete="SET NULL"
        )
    with op.batch_alter_table("expenses") as batch_op:
        batch_op.add_column(sa.Column("voided_by_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key(
            "fk_expenses_voided_by", "users", ["voided_by_id"], ["id"], ondelete="SET NULL"
        )

    op.create_table(
        "sale_refund_items",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("payment_id", sa.String(length=36), nullable=False),
        sa.Column("sale_item_id", sa.String(length=36), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 3), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_sale_refund_item_quantity"),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sale_item_id"], ["sale_items.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "payment_id", "sale_item_id", name="uq_sale_refund_item_payment_line"
        ),
    )

    op.create_table(
        "supplier_purchase_payments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("business_id", sa.String(length=36), nullable=False),
        sa.Column("purchase_id", sa.String(length=36), nullable=False),
        sa.Column("paid_by_id", sa.String(length=36), nullable=True),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("payment_method", sa.String(length=24), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "payment_method IN ('cash', 'bank_transfer', 'pos', 'other')",
            name="ck_supplier_purchase_payment_method",
        ),
        sa.CheckConstraint("amount > 0", name="ck_supplier_purchase_payment_amount"),
        sa.ForeignKeyConstraint(
            ["business_id"], ["businesses.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["purchase_id"], ["supplier_purchases.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["paid_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_supplier_purchase_payments_business_date",
        "supplier_purchase_payments",
        ["business_id", "paid_at"],
    )


def downgrade():
    op.drop_table("sale_refund_items")
    with op.batch_alter_table("expenses") as batch_op:
        batch_op.drop_constraint("fk_expenses_voided_by", type_="foreignkey")
        batch_op.drop_column("voided_by_id")
    with op.batch_alter_table("payments") as batch_op:
        batch_op.drop_constraint("fk_payments_created_by", type_="foreignkey")
        batch_op.drop_column("created_by_id")
    with op.batch_alter_table("sales") as batch_op:
        batch_op.drop_constraint("fk_sales_cancelled_by", type_="foreignkey")
        batch_op.drop_constraint("fk_sales_created_by", type_="foreignkey")
        batch_op.drop_column("cancellation_reason")
        batch_op.drop_column("cancelled_at")
        batch_op.drop_column("cancelled_by_id")
        batch_op.drop_column("created_by_id")
    op.drop_index(
        "ix_supplier_purchase_payments_business_date",
        table_name="supplier_purchase_payments",
    )
    op.drop_table("supplier_purchase_payments")
    op.drop_index(
        "uq_business_invitation_pending_email",
        table_name="business_invitations",
    )
    with op.batch_alter_table("business_invitations") as batch_op:
        batch_op.create_unique_constraint(
            "uq_business_invitation_email_status",
            ["business_id", "email", "status"],
        )
    op.drop_column("recurring_expenses", "schedule_month")
    op.drop_column("recurring_expenses", "schedule_day")
    op.drop_index("uq_expenses_recurring_key", table_name="expenses")
    op.drop_column("expenses", "recurring_key")
    op.drop_column("suppliers", "is_active")
