"""p5_order_completed

Revision ID: acd3970ac04a
Revises: 5cd15f335963
Create Date: 2026-12-19 13:56:26.179787

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'acd3970ac04a'
down_revision: Union[str, None] = '5cd15f335963'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_context().dialect.name == "postgresql":
        with op.get_context().autocommit_block():
            op.execute("ALTER TYPE order_status_enum ADD VALUE IF NOT EXISTS 'COMPLETED'")
    with op.batch_alter_table("orders") as batch_op:
        batch_op.add_column(sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("delivered_by_user_id", sa.Uuid(), nullable=True))
        batch_op.create_foreign_key(
            "fk_orders_delivered_by_user_id_users",
            "users", ["delivered_by_user_id"], ["id"], ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("orders") as batch_op:
        batch_op.drop_constraint("fk_orders_delivered_by_user_id_users", type_="foreignkey")
        batch_op.drop_column("delivered_by_user_id")
        batch_op.drop_column("delivered_at")
    # PostgreSQL cannot drop a single enum value; the application simply stops writing it.
