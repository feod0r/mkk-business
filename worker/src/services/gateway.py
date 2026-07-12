import asyncio
import logging
import random

from src.config import settings
from src.models.payment import Payment

logger = logging.getLogger(__name__)


async def charge(payment: Payment) -> bool:
    """Emulate calling an external payment gateway.

    This always completes without raising — the 10% failure rate is a *business*
    outcome (the gateway declined the charge), not a technical error, so it must never
    trigger message-level retry/DLQ. Only genuine technical failures (a DB error, a
    webhook delivery error) should do that.
    """
    delay = random.uniform(settings.gateway_min_delay_seconds, settings.gateway_max_delay_seconds)  # noqa: S311
    await asyncio.sleep(delay)
    succeeded = random.random() < settings.gateway_success_rate  # noqa: S311
    logger.info(
        "Gateway charged payment %s (%s %s): %s", payment.id, payment.amount, payment.currency, succeeded
    )
    return succeeded
