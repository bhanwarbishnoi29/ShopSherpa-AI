"""Delivery partner messages. The words of a partner are mapped to our own states."""
from typing import Protocol

PARTNER_STATES = {
    "picked_up": "shipped", "in_transit": "shipped", "on the way": "shipped", "out_for_delivery": "shipped",
    "shipped": "shipped", "delivered": "delivered",
}


class DeliveryProvider(Protocol):
    name: str

    def map_state(self, partner_word: str) -> str | None:
        """Our state for a partner's word, or None if the word is unknown."""


class SimulatedDeliveryProvider:
    """No real courier: the merchant records steps by hand, or a script sends signed test messages."""
    name = "simulated"

    def map_state(self, partner_word: str) -> str | None:
        return PARTNER_STATES.get(partner_word.strip().lower())


def get_delivery_provider() -> DeliveryProvider:
    return SimulatedDeliveryProvider()
