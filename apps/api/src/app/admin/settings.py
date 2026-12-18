from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

JOB_BOARDS = ["linkedin", "naukri", "indeed", "google"]
HARD_MAX = {
    "connection_requests": 25,
    "messages": 50,
    "comments": 30,
    "likes": 80,
    "posts": 2,
    "profile_views": 100,
}


class PlatformSettings(Base):
    """Single row (id=1), created by migration 0005."""

    __tablename__ = "platform_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    require_proxy_for_linkedin: Mapped[bool] = mapped_column(default=False)
    browser_concurrency: Mapped[int] = mapped_column(default=3)
    enabled_job_boards: Mapped[list[str]] = mapped_column(JSONB, default=lambda: list(JOB_BOARDS))
    hard_max: Mapped[dict[str, int]] = mapped_column(JSONB, default=lambda: dict(HARD_MAX))


async def get_platform_settings(db: AsyncSession) -> PlatformSettings:
    return await db.get(PlatformSettings, 1)
