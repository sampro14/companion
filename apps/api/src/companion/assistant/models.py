import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from companion.actions.models import Action
from companion.core.db import Base


class Message(Base):
    """One user turn with the assistant's reply and the proposal it produced, if any."""

    __tablename__ = "messages"
    __table_args__ = (
        # A retried request reuses its client id, so it can never create a second proposal.
        UniqueConstraint("user_id", "client_id"),
        Index("ix_messages_user_id_created_at", "user_id", "created_at"),
        Index("ix_messages_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    client_id: Mapped[uuid.UUID] = mapped_column()
    text: Mapped[str] = mapped_column(Text)
    reply: Mapped[str] = mapped_column(Text)
    engine: Mapped[str] = mapped_column(String(64))
    action_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("actions.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    action: Mapped[Action | None] = relationship(lazy="selectin")
