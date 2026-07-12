from uuid import UUID

from pydantic import BaseModel


class PaymentCreatedEvent(BaseModel):
    """Deliberately thin: only the id. The consumer always re-reads current state from
    the DB rather than trusting a payload that could be stale by the time a retried
    message is redelivered.
    """

    payment_id: UUID
