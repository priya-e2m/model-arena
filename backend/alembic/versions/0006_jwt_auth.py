"""add users, refresh_tokens, and nullable user_id on rounds/votes

Revision ID: 0006_jwt_auth
Revises: 0005_response_vendor
Create Date: 2026-12-22
"""
from alembic import op
import sqlalchemy as sa

revision = "0006_jwt_auth"
down_revision = "0005_response_vendor"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=100), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("role", sa.String(length=20), nullable=False, server_default="user"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"], unique=False)
    op.create_index("ix_refresh_tokens_token_hash", "refresh_tokens", ["token_hash"], unique=True)

    with op.batch_alter_table("rounds") as batch_op:
        batch_op.add_column(sa.Column("user_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key("fk_rounds_user_id", "users", ["user_id"], ["id"])
        batch_op.create_index("ix_rounds_user_id", ["user_id"], unique=False)

    with op.batch_alter_table("votes") as batch_op:
        batch_op.add_column(sa.Column("user_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key("fk_votes_user_id", "users", ["user_id"], ["id"])
        batch_op.create_index("ix_votes_user_id", ["user_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("votes") as batch_op:
        batch_op.drop_index("ix_votes_user_id")
        batch_op.drop_constraint("fk_votes_user_id", type_="foreignkey")
        batch_op.drop_column("user_id")

    with op.batch_alter_table("rounds") as batch_op:
        batch_op.drop_index("ix_rounds_user_id")
        batch_op.drop_constraint("fk_rounds_user_id", type_="foreignkey")
        batch_op.drop_column("user_id")

    op.drop_index("ix_refresh_tokens_token_hash", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_user_id", table_name="refresh_tokens")
    op.drop_table("refresh_tokens")

    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
