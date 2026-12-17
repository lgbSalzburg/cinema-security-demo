"""The two deliberately different interpretations of the booking rule."""
from dataclasses import dataclass

LIMIT = 15


@dataclass(frozen=True)
class Context:
    requested: int
    existing_unpaid: int
    ticket_price_cents: int


@dataclass(frozen=True)
class Decision:
    accepted: bool
    deposit_required: bool
    deposit_cents: int
    reason: str


class InsecureBookingPolicy:
    def evaluate(self, context):
        deposit = context.requested > LIMIT
        return Decision(not deposit, deposit, context.requested * context.ticket_price_cents // 2 if deposit else 0,
                        'Per-reservation limit exceeded' if deposit else 'Within per-reservation limit')


class SecureBookingPolicy:
    def evaluate(self, context):
        deposit = context.existing_unpaid + context.requested > LIMIT
        return Decision(not deposit, deposit, context.requested * context.ticket_price_cents // 2 if deposit else 0,
                        'Cumulative unpaid limit exceeded' if deposit else 'Within cumulative unpaid limit')
