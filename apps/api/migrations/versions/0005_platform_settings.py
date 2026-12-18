"""platform settings

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "platform_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("require_proxy_for_linkedin", sa.Boolean(), nullable=False),
        sa.Column("browser_concurrency", sa.Integer(), nullable=False),
        sa.Column("enabled_job_boards", JSONB(), nullable=False),
        sa.Column("hard_max", JSONB(), nullable=False),
    )
    op.execute(
        """
        INSERT INTO platform_settings VALUES (
            1, false, 3, '["linkedin", "naukri", "indeed", "google"]',
            '{"connection_requests": 25, "messages": 50, "comments": 30,
              "likes": 80, "posts": 2, "profile_views": 100}'
        )
        """
    )


def downgrade() -> None:
    op.drop_table("platform_settings")
