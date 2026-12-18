from datetime import UTC, datetime


def now() -> datetime:
    """The only time source in the app, so tests can freeze it."""
    return datetime.now(UTC)
