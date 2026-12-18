import uuid
from datetime import datetime

from sqlalchemy import ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin

LLM_PROVIDERS = {"openai", "anthropic", "google_ai", "openrouter", "groq", "openai_compatible"}
PROVIDERS = LLM_PROVIDERS | {
    "signalhire",
    "tomba",
    "apollo",
    "hunter",
    "mailbox",
    "proxy",
    "github",
}


class Credential(IdMixin, TimestampMixin, Base):
    __tablename__ = "credentials"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[str]
    label: Mapped[str]
    secret_enc: Mapped[str]
    config: Mapped[dict] = mapped_column(JSONB, default=dict)  # non-secret: base_url, model, ...
    last4: Mapped[str]
    status: Mapped[str] = mapped_column(default="untested")  # untested | ok | failed
    last_tested_at: Mapped[datetime | None]
    last_error: Mapped[str | None]
