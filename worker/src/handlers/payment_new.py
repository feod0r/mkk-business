import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from faststream import AckPolicy
from faststream.rabbit.annotations import RabbitMessage

from src.broker import broker
from src.db import SessionLocal
from src.events import PaymentCreatedEvent
from src.models.payment import Payment
from src.services import gateway, webhook
from src.topology import (
    MAX_DELIVERY_ATTEMPTS,
    RETRY_ATTEMPT_HEADER,
    backoff_seconds,
    dead_letter_queue,
    new_queue,
    payments_exchange,
    retry_queue,
)

logger = logging.getLogger(__name__)


@broker.subscriber(new_queue, payments_exchange, ack_policy=AckPolicy.MANUAL)
async def handle_payment_new(body: PaymentCreatedEvent, message: RabbitMessage) -> None:
    attempt = int(message.headers.get(RETRY_ATTEMPT_HEADER, 1))
    try:
        await _process(body.payment_id)
    except Exception:
        logger.exception(
            "Delivery attempt %s/%s failed for payment %s", attempt, MAX_DELIVERY_ATTEMPTS, body.payment_id
        )
        await _handle_failure(body, message, attempt)
        return
    await message.ack()


async def _process(payment_id: UUID) -> None:
    async with SessionLocal() as db:
        payment = await db.get(Payment, payment_id)
        if payment is None:
            logger.warning("Payment %s not found, dropping message", payment_id)
            return

        if payment.status == "pending":
            succeeded = await gateway.charge(payment)
            payment.status = "succeeded" if succeeded else "failed"
            payment.processed_at = datetime.now(UTC)
            await db.commit()
            await db.refresh(payment)
        else:
            # Already processed by an earlier delivery attempt — the gateway must
            # never be charged twice. Only the webhook (below) still needs retrying.
            logger.info("Payment %s already %s, skipping the gateway call", payment_id, payment.status)

        await webhook.send_webhook(payment.webhook_url, _webhook_payload(payment))


def _webhook_payload(payment: Payment) -> dict[str, Any]:
    return {
        "payment_id": str(payment.id),
        "status": payment.status,
        "amount": str(payment.amount),
        "currency": payment.currency,
        "processed_at": payment.processed_at.isoformat() if payment.processed_at else None,
    }


async def _handle_failure(body: PaymentCreatedEvent, message: RabbitMessage, attempt: int) -> None:
    if attempt >= MAX_DELIVERY_ATTEMPTS:
        await broker.publish(
            body,
            exchange=payments_exchange,
            routing_key=dead_letter_queue.routing_key,
            headers={RETRY_ATTEMPT_HEADER: str(attempt)},
        )
    else:
        delay = backoff_seconds(attempt)
        await broker.publish(
            body,
            exchange=payments_exchange,
            routing_key=retry_queue.routing_key,
            headers={RETRY_ATTEMPT_HEADER: str(attempt + 1)},
            expiration=delay,
        )
        logger.warning("Payment %s scheduled for attempt #%s in %.1fs", body.payment_id, attempt + 1, delay)
    # We've explicitly re-published (or routed to the DLQ) as a distinct message, so the
    # original delivery is done — ack it rather than nack/requeue.
    await message.ack()
