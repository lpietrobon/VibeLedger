"""Investment flow arithmetic. Call only with verified, complete evidence."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class Flow:
    account_id: int
    date: date
    value: Decimal
    direction: str
    counterpart_account_id: int | None = None
    pair_id: str | None = None


def account_performance(opening: Decimal, closing: Decimal, flows: list[Flow], selected: set[int]):
    """Use only source-validated amounts and complete windows; callers own coverage checks."""
    if not selected or not opening.is_finite() or not closing.is_finite():
        raise ValueError('valid values and account scope required')
    pairs = {}
    for flow in flows:
        if not flow.value.is_finite() or flow.value < 0 or flow.direction not in ('in', 'out'):
            raise ValueError('invalid flow')
        if (flow.counterpart_account_id is None) != (flow.pair_id is None):
            raise ValueError('a counterpart requires a verified pair')
        if flow.pair_id is not None:
            pairs.setdefault(flow.pair_id, []).append(flow)
    for legs in pairs.values():
        if (len(legs) != 2 or legs[0].account_id == legs[1].account_id
            or legs[0].account_id != legs[1].counterpart_account_id
            or legs[1].account_id != legs[0].counterpart_account_id
            or legs[0].direction == legs[1].direction or legs[0].value != legs[1].value):
            raise ValueError('incomplete or inconsistent transfer evidence')
    deposits = withdrawals = Decimal(0)
    for flow in flows:
        if flow.account_id not in selected or flow.counterpart_account_id in selected:
            continue
        if flow.direction == 'in':
            deposits += flow.value
        else:
            withdrawals += flow.value
    capital = opening + deposits - withdrawals
    return {'deposits': deposits, 'withdrawals': withdrawals, 'capital': capital, 'gain': closing - capital}
