import logging

from faststream import AckPolicy
from faststream.rabbit.annotations import RabbitMessage

from src.broker import broker
from src.events import PaymentCreatedEvent
from src.topology import MAX_DELIVERY_ATTEMPTS, dead_letter_queue, payments_exchange

logger = logging.getLogger(__name__)


@broker.subscriber(dead_letter_queue, payments_exchange, ack_policy=AckPolicy.MANUAL)
async def handle_payment_dead(body: PaymentCreatedEvent, message: RabbitMessage) -> None:
    logger.error(
        "Payment %s exhausted all %s delivery attempts and landed in the DLQ — needs manual investigation",
        body.payment_id,
        MAX_DELIVERY_ATTEMPTS,
    )
    await message.ack()
