"""add negative vote flag

Revision ID: 0002_negative_vote
Revises: 0001_initial
Create Date: 2026-12-18
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '0002_negative_vote'
down_revision = '0001_initial'
branch_labels = None
depends_on = None

OLD_VOTE_CHECK = (
    "(is_tie = true AND winning_response_id IS NULL) OR "
    "(is_tie = false AND winning_response_id IS NOT NULL)"
)

NEW_VOTE_CHECK = (
    "(is_negative = true AND is_tie = false AND winning_response_id IS NULL) OR "
    "(is_negative = false AND is_tie = true AND winning_response_id IS NULL) OR "
    "(is_negative = false AND is_tie = false AND winning_response_id IS NOT NULL)"
)


def upgrade() -> None:
    # Batch mode recreates the table on SQLite and uses native ALTER on PostgreSQL.
    with op.batch_alter_table('votes') as batch_op:
        batch_op.add_column(
            sa.Column('is_negative', sa.Boolean(), nullable=False, server_default=sa.text('false'))
        )
        batch_op.drop_constraint('ck_vote_tie_consistency', type_='check')
        batch_op.create_check_constraint('ck_vote_tie_consistency', NEW_VOTE_CHECK)


def downgrade() -> None:
    with op.batch_alter_table('votes') as batch_op:
        batch_op.drop_constraint('ck_vote_tie_consistency', type_='check')
        batch_op.create_check_constraint('ck_vote_tie_consistency', OLD_VOTE_CHECK)
        batch_op.drop_column('is_negative')
