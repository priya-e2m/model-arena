"""vote choice enum and judge_verdicts table

Revision ID: 0003_vote_choice_and_judge
Revises: 0002_negative_vote
Create Date: 2026-12-18
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_vote_choice_and_judge"
down_revision = "0002_negative_vote"
branch_labels = None
depends_on = None

OLD_VOTE_CHECK = (
    "(is_negative = true AND is_tie = false AND winning_response_id IS NULL) OR "
    "(is_negative = false AND is_tie = true AND winning_response_id IS NULL) OR "
    "(is_negative = false AND is_tie = false AND winning_response_id IS NOT NULL)"
)

NEW_VOTE_CHECK = (
    "(choice IN ('A', 'B', 'C') AND winning_response_id IS NOT NULL) OR "
    "(choice IN ('tie', 'none') AND winning_response_id IS NULL)"
)


def upgrade() -> None:
    with op.batch_alter_table("votes") as batch_op:
        batch_op.add_column(sa.Column("choice", sa.String(length=10), nullable=True))

    op.execute(
        """
        UPDATE votes
        SET choice = CASE
            WHEN is_negative THEN 'none'
            WHEN is_tie THEN 'tie'
            ELSE COALESCE(
                (SELECT responses.anonymous_label FROM responses WHERE responses.id = votes.winning_response_id),
                'A'
            )
        END
        """
    )

    with op.batch_alter_table("votes") as batch_op:
        batch_op.alter_column("choice", existing_type=sa.String(length=10), nullable=False)
        batch_op.drop_constraint("ck_vote_tie_consistency", type_="check")
        batch_op.drop_column("is_tie")
        batch_op.drop_column("is_negative")
        batch_op.create_check_constraint("ck_vote_choice_consistency", NEW_VOTE_CHECK)

    op.create_table(
        "judge_verdicts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("round_id", sa.String(length=36), nullable=False),
        sa.Column("judge_provider", sa.String(length=50), nullable=False),
        sa.Column("judge_model_id", sa.String(length=150), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("choice", sa.String(length=10), nullable=True),
        sa.Column("winning_response_id", sa.String(length=36), nullable=True),
        sa.Column("reasoning", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("estimated_cost", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["round_id"], ["rounds.id"]),
        sa.ForeignKeyConstraint(["winning_response_id"], ["responses.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("round_id"),
    )
    op.create_index("ix_judge_verdicts_round_id", "judge_verdicts", ["round_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_judge_verdicts_round_id", table_name="judge_verdicts")
    op.drop_table("judge_verdicts")

    with op.batch_alter_table("votes") as batch_op:
        batch_op.add_column(sa.Column("is_tie", sa.Boolean(), nullable=False, server_default=sa.text("false")))
        batch_op.add_column(sa.Column("is_negative", sa.Boolean(), nullable=False, server_default=sa.text("false")))
        batch_op.drop_constraint("ck_vote_choice_consistency", type_="check")
        batch_op.drop_column("choice")
        batch_op.create_check_constraint("ck_vote_tie_consistency", OLD_VOTE_CHECK)
