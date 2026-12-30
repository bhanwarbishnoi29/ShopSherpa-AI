"""Payment partner interface and the simulated partner. No card or UPI data is ever accepted."""
import json
import time
import uuid
from functools import lru_cache
from typing import Protocol

from app.core.config import get_settings
from app.core.crypto import sign


class PaymentProvider(Protocol):
    name: str

    def create(self, amount_paise: int) -> str:
        """Start a payment and return the partner's reference."""

    def page_url(self, payment_id: str) -> str:
        """Where the buyer pays."""

    def ask_status(self, provider_ref: str) -> str:
        """For a payment without an answer: succeeded, failed or pending."""

    def refund(self, provider_ref: str, amount_paise: int) -> str:
        """Send a refund and return its reference."""

    def refund_done(self, refund_ref: str) -> bool: ...


class SimulatedPaymentProvider:
    """Stands in for a licensed partner. Its messages are signed like real ones."""
    name = "simulated"

    def create(self, amount_paise: int) -> str:
        return f"sim_pay_{uuid.uuid4().hex[:16]}"

    def page_url(self, payment_id: str) -> str:
        return f"/pay/{payment_id}"

    def ask_status(self, provider_ref: str) -> str:
        return "failed"  # no message after ten minutes means that the buyer left the pretend payment page

    def refund(self, provider_ref: str, amount_paise: int) -> str:
        return f"sim_ref_{uuid.uuid4().hex[:16]}"

    def refund_done(self, refund_ref: str) -> bool:
        return True

    @staticmethod
    def make_message(provider_ref: str, status: str, amount_paise: int, event_id: str | None = None) -> tuple[bytes, str, str]:
        """Body, timestamp and signature, exactly as they would arrive at /integrations/payment-events."""
        body = json.dumps({"event_id": event_id or f"evt_{uuid.uuid4().hex[:16]}", "payment_id": provider_ref,
                           "status": status, "amount": f"{amount_paise / 100:.2f}"}).encode()
        timestamp = str(int(time.time()))
        return body, timestamp, sign(get_settings().partner_webhook_secret, timestamp, body)


@lru_cache
def get_payment_provider() -> SimulatedPaymentProvider:
    return SimulatedPaymentProvider()
