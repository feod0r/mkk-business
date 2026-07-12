import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Numeric, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from src.db import Base

# Mirrors app/src/models/payment.py column-for-column: `api` and `consumer` are separate
# deployable projects (separate pyproject.toml/Dockerfile) reading and writing the same
# `payments` table, so this definition can't just be imported from the other project.
# `app/` owns the schema — its Alembic migrations are the source of truth; if a column
# changes there, this copy needs the matching edit.


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3))  # RUB | USD | EUR
    description: Mapped[str | None] = mapped_column(String, default=None)
    # Named `metadata_json` (not `metadata`) — that name is reserved by
    # DeclarativeBase.metadata; the JSON column itself is still called "metadata".
    metadata_json: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
    status: Mapped[str] = mapped_column(
        String(16), default="pending", index=True
    )  # pending | succeeded | failed
    idempotency_key: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    webhook_url: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
