from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, status

from src.deps import DbSession
from src.schemas.payment import PaymentAccepted, PaymentCreate, PaymentOut
from src.security import verify_api_key
from src.services import payments as payments_service

router = APIRouter(prefix="/api/v1", tags=["payments"], dependencies=[Depends(verify_api_key)])

IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=255)]


@router.post("/payments", response_model=PaymentAccepted, status_code=status.HTTP_202_ACCEPTED)
async def create_payment(
    body: PaymentCreate, db: DbSession, idempotency_key: IdempotencyKey
) -> PaymentAccepted:
    payment = await payments_service.create_payment(db, idempotency_key, body)
    return PaymentAccepted(payment_id=payment.id, status=payment.status, created_at=payment.created_at)


@router.get("/payments/{payment_id}", response_model=PaymentOut)
async def get_payment(payment_id: UUID, db: DbSession) -> PaymentOut:
    payment = await payments_service.get_payment(db, payment_id)
    if payment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payment not found")
    return PaymentOut(
        id=payment.id,
        amount=payment.amount,
        currency=payment.currency,
        description=payment.description,
        metadata=payment.metadata_json,
        status=payment.status,
        webhook_url=payment.webhook_url,
        created_at=payment.created_at,
        processed_at=payment.processed_at,
    )
