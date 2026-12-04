"""Everything the program reads from or writes to the database goes through these functions."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update

from app.database.connection import get_session_factory
from app.database.models import Message, User


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)  # stored as naive UTC everywhere


def begin_message(user_key: str, channel: str, text: str, counted: bool) -> int:
    """Record that a message arrived. Creates the user the first time we see them. Returns the message id."""
    now = utcnow()
    with get_session_factory()() as session, session.begin():
        user = session.get(User, user_key)
        if user is None:
            user = User(user_key=user_key, channel=channel, first_seen=now, last_seen=now, message_count=0, strike_count=0)
            session.add(user)
            session.flush()  # the user row must exist before a message row points at it
        user.last_seen = now
        user.message_count += 1
        # Refused messages were never answered, so we don't keep their text (saves space and privacy).
        text_to_keep = None
        if counted:
            text_to_keep = text

        message = Message(
            user_key=user_key,
            created_at=now,
            counted=counted,
            status="in_progress",
            original_text=text_to_keep,
        )
        session.add(message)
        session.flush()
        return message.id


def finish_message(message_id: int, status: str, *, reason=None, reply_text=None, category=None, cited_sources=None,
                   flags=None, llm_calls=0, tokens_in=0, tokens_out=0, latency_ms=None, text_sent_to_llm=None) -> None:
    with get_session_factory()() as session, session.begin():
        session.execute(
            update(Message).where(Message.id == message_id).values(
                status=status, reason=reason, reply_text=reply_text, category=category, cited_sources=cited_sources,
                flags=flags, llm_calls=llm_calls, tokens_in=tokens_in, tokens_out=tokens_out,
                latency_ms=latency_ms, text_sent_to_llm=text_sent_to_llm,
            )
        )


def count_counted(user_key: str, since: datetime) -> tuple[int, int]:
    """(this person's, whole shop's) number of messages that passed Layer 3 since `since` (UTC)."""
    with get_session_factory()() as session:
        mine = session.scalar(select(func.count()).select_from(Message).where(
            Message.user_key == user_key, Message.counted.is_(True), Message.created_at >= since))
        everyone = session.scalar(select(func.count()).select_from(Message).where(
            Message.counted.is_(True), Message.created_at >= since))
        return mine or 0, everyone or 0


def purge_old_texts(days: int, now: datetime | None = None) -> int:
    """Erase the text columns of messages older than `days`. Keeps time, outcome and counts. Returns how many rows changed."""
    cutoff = (now or utcnow()) - timedelta(days=days)
    with get_session_factory()() as session, session.begin():
        result = session.execute(
            update(Message)
            .where(Message.created_at < cutoff)
            .where((Message.original_text.is_not(None)) | (Message.text_sent_to_llm.is_not(None)) | (Message.reply_text.is_not(None)))
            .values(original_text=None, text_sent_to_llm=None, reply_text=None)
        )
        return result.rowcount


def is_blocked(user_key: str, now: datetime | None = None) -> bool:
    """True while this person's chat is paused because of too many strong attack flags."""
    now = now or utcnow()
    with get_session_factory()() as session:
        user = session.get(User, user_key)
        if user is None:
            return False
        if user.blocked_until is None:
            return False
        return user.blocked_until > now


def add_strike(user_key: str, strike_limit: int, block_hours: int, now: datetime | None = None) -> int:
    """One more strong attack flag for this person. Every `strike_limit` strikes pauses the chat for `block_hours`.
    Returns the new strike total."""
    now = now or utcnow()
    with get_session_factory()() as session, session.begin():
        user = session.get(User, user_key)
        user.strike_count += 1
        if user.strike_count % strike_limit == 0:
            user.blocked_until = now + timedelta(hours=block_hours)
        return user.strike_count
