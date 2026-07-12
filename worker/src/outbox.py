import asyncio
import logging
from datetime import UTC, datetime

from sqlalchemy import select

from src.broker import broker
from src.config import settings
from src.db import SessionLocal
from src.events import PaymentCreatedEvent
from src.models.outbox import PAYMENT_CREATED_EVENT, Outbox
from src.topology import new_queue, payments_exchange

logger = logging.getLogger(__name__)


async def _relay_batch() -> int:
    async with SessionLocal() as db:
        # SKIP LOCKED means a second relay instance (if this were ever scaled beyond
        # one) would pick up a different batch instead of blocking on or double-sending
        # the same rows.
        rows = (
            await db.scalars(
                select(Outbox)
                .where(Outbox.status == "pending", Outbox.event_type == PAYMENT_CREATED_EVENT)
                .order_by(Outbox.created_at)
                .limit(settings.outbox_batch_size)
                .with_for_update(skip_locked=True)
            )
        ).all()

        published = 0
        for row in rows:
            try:
                await broker.publish(
                    PaymentCreatedEvent(payment_id=row.aggregate_id),
                    exchange=payments_exchange,
                    routing_key=new_queue.routing_key,
                )
            except Exception:
                logger.exception("Failed to publish outbox event %s, will retry next poll", row.id)
                row.attempts += 1
                continue
            row.status = "published"
            row.published_at = datetime.now(UTC)
            published += 1

        await db.commit()
        return published


async def run() -> None:
    while True:
        try:
            published = await _relay_batch()
        except Exception:
            logger.exception("Outbox relay batch failed")
            published = 0
        # A full batch means more rows might be waiting — drain immediately instead of
        # idling; anything less means we're caught up, so poll on the normal interval.
        if published < settings.outbox_batch_size:
            await asyncio.sleep(settings.outbox_poll_interval_seconds)
