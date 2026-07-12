from typing import Any

import httpx

from src.config import settings


async def send_webhook(url: str, payload: dict[str, Any]) -> None:
    """Deliver a webhook. Raises on any non-2xx response, timeout, or connection error —
    the caller (src/handlers/payment_new.py) treats that as a technical failure worth
    retrying, as opposed to `src/services/gateway.py`'s emulated decline, which is not.
    """
    async with httpx.AsyncClient(timeout=settings.webhook_timeout_seconds) as client:
        response = await client.post(url, json=payload)
        response.raise_for_status()
