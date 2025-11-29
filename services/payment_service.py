import uuid
from datetime import datetime

from yookassa import Payment

async def create_yookassa_payment(amount: float, order_id: int, return_url: str) -> dict:
    amount_str = f"{amount:.2f}"

    payment = Payment.create({
        "amount": {
            "value": amount_str,
            "currency": "RUB"
        },
        "confirmation": {
            "type": "redirect",
            "return_url": return_url
        },
        "capture": True,
        "metadata": {
            "order_id": str(order_id)
        }
    })

    return {
        "payment_id": payment.id,
        "confirmation_url": payment.confirmation.confirmation_url
    }


async def check_payment_status(payment_id: str) -> str:
    payment = Payment.find_one(payment_id)
    return payment.status