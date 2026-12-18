"""add is_demo flag to rounds

Revision ID: 0004_round_is_demo
Revises: 0003_vote_choice_and_judge
Create Date: 2026-12-18
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_round_is_demo"
down_revision = "0003_vote_choice_and_judge"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("rounds") as batch_op:
        batch_op.add_column(sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")))


def downgrade() -> None:
    with op.batch_alter_table("rounds") as batch_op:
        batch_op.drop_column("is_demo")
