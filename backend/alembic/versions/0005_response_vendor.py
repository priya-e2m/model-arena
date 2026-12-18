"""add vendor column to responses

Revision ID: 0005_response_vendor
Revises: 0004_round_is_demo
Create Date: 2026-12-18
"""
from alembic import op
import sqlalchemy as sa

revision = "0005_response_vendor"
down_revision = "0004_round_is_demo"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("responses") as batch_op:
        batch_op.add_column(sa.Column("vendor", sa.String(length=100), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("responses") as batch_op:
        batch_op.drop_column("vendor")
