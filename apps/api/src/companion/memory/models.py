"""Facts the user approved saving, such as "Ravi ka budget 5 lakh hai"."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from companion.core.db import Base
from companion.planner.models import OwnedRecord


class Fact(OwnedRecord, Base):
    __tablename__ = "facts"

    text: Mapped[str] = mapped_column(String(300))
    # Where it came from: the words the user said.
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL")
    )
    # A correction points at the fact it corrects, which is kept so the correction can be undone.
    replaces_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("facts.id", ondelete="SET NULL")
    )
    replaced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
