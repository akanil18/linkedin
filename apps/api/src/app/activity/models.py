import uuid
from datetime import datetime

from sqlalchemy import ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core import clock
from app.core.db import Base, IdMixin


class ActionLog(IdMixin, Base):
    __tablename__ = "action_log"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str]
    target: Mapped[str | None]
    result: Mapped[str] = mapped_column(default="ok")  # ok | failed | skipped
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)  # never secrets
    created_at: Mapped[datetime] = mapped_column(default=clock.now, index=True)
