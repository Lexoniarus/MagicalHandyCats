from magical_handy_cats.games.blackjack import Blackjack
from magical_handy_cats.games.playing_cards import STANDARD_DECK, Card


def arranged_game(*cards: Card) -> Blackjack:
    def arrange(deck):
        deck[:] = [c for c in STANDARD_DECK if c not in cards] + list(reversed(cards))

    return Blackjack(shuffle_deck=arrange)


def card(rank: str, suit: str = "clubs") -> Card:
    return Card(suit, rank.zfill(2) if rank.isdecimal() else rank)
