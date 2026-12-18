"""initial schema

Revision ID: 0001_initial
Revises: 
Create Date: 2026-12-18
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '0001_initial'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'prompts',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('seed_key', sa.String(length=100), nullable=True),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('category', sa.String(length=50), nullable=False),
        sa.Column('prompt_text', sa.Text(), nullable=False),
        sa.Column('evaluation_guidelines', sa.Text(), nullable=False),
        sa.Column('is_seeded', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('seed_key'),
    )
    op.create_index('ix_prompts_category', 'prompts', ['category'])

    op.create_table(
        'rounds',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('prompt_id', sa.String(length=36), sa.ForeignKey('prompts.id'), nullable=True),
        sa.Column('custom_prompt_text', sa.Text(), nullable=True),
        sa.Column('category', sa.String(length=50), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_rounds_category', 'rounds', ['category'])

    op.create_table(
        'responses',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('round_id', sa.String(length=36), sa.ForeignKey('rounds.id'), nullable=False),
        sa.Column('model_key', sa.String(length=100), nullable=False),
        sa.Column('provider', sa.String(length=50), nullable=False),
        sa.Column('model_id', sa.String(length=200), nullable=False),
        sa.Column('display_position', sa.Integer(), nullable=False),
        sa.Column('anonymous_label', sa.String(length=1), nullable=False),
        sa.Column('text', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('latency_ms', sa.Integer(), nullable=True),
        sa.Column('input_tokens', sa.Integer(), nullable=True),
        sa.Column('output_tokens', sa.Integer(), nullable=True),
        sa.Column('actual_cost', sa.Float(), nullable=True),
        sa.Column('estimated_cost', sa.Float(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('round_id', 'display_position', name='uq_round_display_position'),
        sa.UniqueConstraint('round_id', 'anonymous_label', name='uq_round_anonymous_label'),
    )
    op.create_index('ix_responses_round_id', 'responses', ['round_id'])

    op.create_table(
        'votes',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('round_id', sa.String(length=36), sa.ForeignKey('rounds.id'), nullable=False),
        sa.Column('evaluator_id', sa.String(length=100), nullable=False),
        sa.Column('winning_response_id', sa.String(length=36), sa.ForeignKey('responses.id'), nullable=True),
        sa.Column('is_tie', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('round_id', 'evaluator_id', name='uq_round_evaluator'),
        sa.CheckConstraint(
            "(is_tie = true AND winning_response_id IS NULL) OR (is_tie = false AND winning_response_id IS NOT NULL)",
            name='ck_vote_tie_consistency',
        ),
    )
    op.create_index('ix_votes_round_id', 'votes', ['round_id'])


def downgrade() -> None:
    op.drop_index('ix_votes_round_id', table_name='votes')
    op.drop_table('votes')
    op.drop_index('ix_responses_round_id', table_name='responses')
    op.drop_table('responses')
    op.drop_index('ix_rounds_category', table_name='rounds')
    op.drop_table('rounds')
    op.drop_index('ix_prompts_category', table_name='prompts')
    op.drop_table('prompts')
