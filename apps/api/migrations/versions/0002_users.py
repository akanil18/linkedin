"""users: full columns

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_hash", sa.Text(), nullable=False))
    op.add_column("users", sa.Column("name", sa.Text(), nullable=False))
    op.add_column("users", sa.Column("role", sa.Text(), nullable=False, server_default="user"))
    op.add_column("users", sa.Column("status", sa.Text(), nullable=False, server_default="active"))
    op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True)))
    op.add_column("users", sa.Column("consent_accepted_at", sa.DateTime(timezone=True)))
    op.add_column(
        "users", sa.Column("timezone", sa.Text(), nullable=False, server_default="Asia/Kolkata")
    )
    op.add_column(
        "users", sa.Column("work_start", sa.Time(), nullable=False, server_default="09:30")
    )
    op.add_column("users", sa.Column("work_end", sa.Time(), nullable=False, server_default="19:00"))
    op.add_column(
        "users", sa.Column("failed_logins", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column("users", sa.Column("locked_until", sa.DateTime(timezone=True)))
    op.create_check_constraint("users_role", "users", "role IN ('user', 'admin')")
    op.create_check_constraint("users_status", "users", "status IN ('active', 'suspended')")


def downgrade() -> None:
    for col in (
        "locked_until",
        "failed_logins",
        "work_end",
        "work_start",
        "timezone",
        "consent_accepted_at",
        "email_verified_at",
        "status",
        "role",
        "name",
        "password_hash",
    ):
        op.drop_column("users", col)
