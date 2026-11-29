from dataclasses import dataclass

from ...games.blackjack import Table
from ...games.playing_cards import Card


@dataclass(frozen=True, slots=True)
class HandView:
    cards: tuple[Card | None, ...] = ()


def project_dealer_hand(table: Table) -> HandView:
    return HandView(table.dealer)
