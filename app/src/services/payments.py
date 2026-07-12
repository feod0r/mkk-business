from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.outbox import PAYMENT_CREATED_EVENT, Outbox
from src.models.payment import Payment
from src.schemas.payment import PaymentCreate


async def _get_by_idempotency_key(db: AsyncSession, idempotency_key: str) -> Payment | None:
    return await db.scalar(select(Payment).where(Payment.idempotency_key == idempotency_key))


async def create_payment(db: AsyncSession, idempotency_key: str, data: PaymentCreate) -> Payment:
    """Create a payment and its outbox event in one transaction (the outbox pattern:
    the row proving "an event must be published" can never be committed without the
    business row it describes, or vice versa).

    Replays of the same Idempotency-Key return the original payment unchanged instead
    of creating a duplicate. Two concurrent requests with the same key can both pass
    the pre-check below before either commits — the `idempotency_key` unique constraint
    is what actually prevents the duplicate; the `IntegrityError` handler just turns
    that race into the same idempotent-replay response instead of a 500.
    """
    existing = await _get_by_idempotency_key(db, idempotency_key)
    if existing is not None:
        return existing

    payment = Payment(
        amount=data.amount,
        currency=data.currency,
        description=data.description,
        metadata_json=data.metadata,
        webhook_url=str(data.webhook_url),
        idempotency_key=idempotency_key,
    )
    db.add(payment)
    try:
        await db.flush()
        db.add(
            Outbox(
                aggregate_id=payment.id,
                event_type=PAYMENT_CREATED_EVENT,
                payload={"payment_id": str(payment.id)},
            )
        )
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing = await _get_by_idempotency_key(db, idempotency_key)
        if existing is None:
            raise
        return existing

    await db.refresh(payment)
    return payment


async def get_payment(db: AsyncSession, payment_id: UUID) -> Payment | None:
    return await db.get(Payment, payment_id)
