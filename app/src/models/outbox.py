import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from src.db import Base

# The only event this service emits today. Kept as a top-level constant (rather than a
# DB enum) since app/src/services/payments.py (writer) and worker/src/outbox.py
# (reader) both need it, in two separately deployable projects, and neither owns the
# other.
PAYMENT_CREATED_EVENT = "payment.created"


class Outbox(Base):
    """Transactional outbox: written in the same DB transaction as the business row it
    describes, so a payment is never committed without a durable record of the event
    that must eventually reach RabbitMQ — see worker/src/outbox.py for the publisher
    side of the pattern. This is the schema-owning copy (migrations live in
    app/alembic/versions/); worker/src/models/outbox.py mirrors it to query the same
    table from a separate deployable project.
    """

    __tablename__ = "outbox"

    id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    aggregate_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), index=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    payload: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)  # pending | published
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
