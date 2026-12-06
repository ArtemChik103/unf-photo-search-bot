"""Add users table and search_logs metrics columns.

Revision ID: 0002_users_and_search_metrics
Revises: 0001_initial_search_tables
Create Date: 2026-12-06
"""

from alembic import op
import sqlalchemy as sa

revision = "0002_users_and_search_metrics"
down_revision = "0001_initial_search_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("max_user_id", sa.String(length=128), nullable=False),
        sa.Column("username", sa.String(length=255), nullable=True),
        sa.Column("first_name", sa.String(length=255), nullable=True),
        sa.Column("last_name", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("max_user_id"),
    )
    op.create_index("ix_users_max_user_id", "users", ["max_user_id"], unique=True)

    op.add_column("search_logs", sa.Column("user_id", sa.Integer(), nullable=True))
    op.add_column("search_logs", sa.Column("image_hash", sa.String(length=64), nullable=True))
    op.add_column("search_logs", sa.Column("vision_provider", sa.String(length=64), nullable=True))
    op.add_column("search_logs", sa.Column("raw_ocr_text", sa.Text(), nullable=True))
    op.add_column("search_logs", sa.Column("execution_time_ms", sa.Integer(), nullable=True))

    op.create_foreign_key(
        "fk_search_logs_user_id_users",
        "search_logs",
        "users",
        ["user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_search_logs_user_id", "search_logs", ["user_id"], unique=False)
    op.create_index("ix_search_logs_image_hash", "search_logs", ["image_hash"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_search_logs_image_hash", table_name="search_logs")
    op.drop_index("ix_search_logs_user_id", table_name="search_logs")
    op.drop_constraint("fk_search_logs_user_id_users", "search_logs", type_="foreignkey")

    op.drop_column("search_logs", "execution_time_ms")
    op.drop_column("search_logs", "raw_ocr_text")
    op.drop_column("search_logs", "vision_provider")
    op.drop_column("search_logs", "image_hash")
    op.drop_column("search_logs", "user_id")

    op.drop_index("ix_users_max_user_id", table_name="users")
    op.drop_table("users")
