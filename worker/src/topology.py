from faststream.rabbit import ExchangeType, RabbitExchange, RabbitQueue

from src.broker import broker
from src.config import settings

EXCHANGE_NAME = "payments"
NEW_ROUTING_KEY = "payments.new"
RETRY_ROUTING_KEY = "payments.retry"
DEAD_ROUTING_KEY = "payments.dead"

# Custom header we manage ourselves (rather than parsing RabbitMQ's native `x-death`
# array) — explicit and easy to reason about: it's just "which delivery attempt is
# this", set by us on every retry publish.
RETRY_ATTEMPT_HEADER = "x-delivery-attempt"

MAX_DELIVERY_ATTEMPTS = settings.max_delivery_attempts
RETRY_BASE_DELAY_SECONDS = settings.retry_base_delay_seconds

payments_exchange = RabbitExchange(EXCHANGE_NAME, type=ExchangeType.DIRECT, durable=True)

new_queue = RabbitQueue(NEW_ROUTING_KEY, durable=True, routing_key=NEW_ROUTING_KEY)

# Failed deliveries wait out their backoff here rather than on `new_queue`: no queue-level
# TTL is set (RabbitMQ queue TTL is fixed per queue), instead each retry publish carries
# its own per-message `expiration` so the delay can grow exponentially. Once a message's
# TTL elapses, its dead-letter-exchange/routing-key below send it straight back onto
# `new_queue` — no separate "replay" process needed.
retry_queue = RabbitQueue(
    RETRY_ROUTING_KEY,
    durable=True,
    routing_key=RETRY_ROUTING_KEY,
    arguments={
        "x-dead-letter-exchange": EXCHANGE_NAME,
        "x-dead-letter-routing-key": NEW_ROUTING_KEY,
    },
)

# Terminal queue for messages that exhausted MAX_DELIVERY_ATTEMPTS. A real consumer is
# attached to it (src/handlers/payment_dead.py::handle_payment_dead) purely to
# log/record the failure loudly — it is not retried further from there.
dead_letter_queue = RabbitQueue(DEAD_ROUTING_KEY, durable=True, routing_key=DEAD_ROUTING_KEY)


def backoff_seconds(failed_attempt: int) -> float:
    """Delay before retrying, given the attempt number that just failed (1-indexed)."""
    return RETRY_BASE_DELAY_SECONDS * (2 ** (failed_attempt - 1))


async def declare_retry_topology() -> None:
    """Declare and bind `retry_queue` without attaching a consumer to it.

    `@broker.subscriber(...)` declares+binds its queue automatically once `broker.start()`
    runs, which is how `new_queue` and `dead_letter_queue` come into being. `retry_queue`
    deliberately has no subscriber — messages must sit there untouched until their
    `expiration` elapses — so it needs this explicit declare+bind instead.
    """
    exchange = await broker.declare_exchange(payments_exchange)
    queue = await broker.declare_queue(retry_queue)
    await queue.bind(exchange, routing_key=RETRY_ROUTING_KEY)
