"""Short communication expressions, independent of care and idle movement."""

from __future__ import annotations

from enum import StrEnum


class Expression(StrEnum):
    NEUTRAL = "neutral"
    POSITIVE = "positive"
    QUESTIONING = "questioning"
    WORRIED = "worried"
    DOWNCAST = "downcast"
    FIRM = "firm"


EXPRESSION_CLIPS = {
    Expression.NEUTRAL: "rest-neutral",
    Expression.POSITIVE: "expression-positive",
    Expression.QUESTIONING: "expression-questioning",
    Expression.WORRIED: "expression-worried",
    Expression.DOWNCAST: "expression-downcast",
    Expression.FIRM: "expression-firm",
}


def event_expression(event: str) -> Expression | None:
    """Only explicitly authored semantic events, never sentiment from words."""
    return {
        "game_ttt_block": Expression.WORRIED,
        "game_ttt_player_threat": Expression.WORRIED,
        "game_ttt_finish": Expression.POSITIVE,
        "game_ttt_fork": Expression.POSITIVE,
        "game_ttt_threat": Expression.POSITIVE,
        "game_ttt_balanced": Expression.QUESTIONING,
        "game_ttt_mistake": Expression.WORRIED,
        "game_ttt_mistake_draw": Expression.WORRIED,
        "game_ttt_forced_player": Expression.WORRIED,
        "game_ttt_forced_companion": Expression.POSITIVE,
        "game_ttt_player_win": Expression.DOWNCAST,
        "game_ttt_companion_win": Expression.POSITIVE,
        "game_ttt_draw": Expression.QUESTIONING,
        "cursor_notice_playful": Expression.QUESTIONING,
        "cursor_play_start": Expression.QUESTIONING,
        "cursor_play_more": Expression.POSITIVE,
        "cursor_play_peak": Expression.POSITIVE,
        "cursor_warning_near_fast": Expression.WORRIED,
        "cursor_fear_response": Expression.WORRIED,
        "rapid_click": Expression.FIRM,
        "sleep_click": Expression.FIRM,
        "game_greeting": Expression.POSITIVE,
        "game_ttt_greeting": Expression.QUESTIONING,
        "game_blackjack_greeting": Expression.QUESTIONING,
        "game_c4_greeting": Expression.QUESTIONING,
        "game_bj_stand": Expression.QUESTIONING,
        "game_bj_wait": Expression.QUESTIONING,
        "game_bj_welcome": Expression.POSITIVE,
        "game_bj_reveal": Expression.QUESTIONING,
        "game_bj_win": Expression.POSITIVE,
        "game_bj_loss": Expression.POSITIVE,
        "game_bj_draw": Expression.QUESTIONING,
        "game_bj_aside": Expression.DOWNCAST,
        "game_mm_greeting": Expression.QUESTIONING,
        "game_player_win": Expression.DOWNCAST,
        "game_round_player_win": Expression.DOWNCAST,
        "game_c4_player_win": Expression.DOWNCAST,
        "game_companion_win": Expression.POSITIVE,
        "game_round_companion_win": Expression.POSITIVE,
        "game_c4_companion_win": Expression.POSITIVE,
        "game_draw": Expression.QUESTIONING,
        "game_round_draw": Expression.QUESTIONING,
        "game_c4_draw": Expression.QUESTIONING,
        "game_c4_block": Expression.POSITIVE,
        "game_c4_blocked": Expression.QUESTIONING,
        "game_mm_player_win": Expression.POSITIVE,
        "game_mm_snack_win": Expression.POSITIVE,
        "game_mm_spare_key": Expression.WORRIED,
        "game_mm_snack_done": Expression.POSITIVE,
        "game_mm_companion_win": Expression.WORRIED,
        "game_mm_progress": Expression.QUESTIONING,
        "game_mm_last": Expression.WORRIED,
        "game_quiz_release": Expression.POSITIVE,
        "game_quiz_lock": Expression.QUESTIONING,
        "game_quiz_meta": Expression.DOWNCAST,
        "game_quiz_wait": Expression.QUESTIONING,
        "game_quiz_greeting": Expression.QUESTIONING,
        "game_quiz_correct": Expression.POSITIVE,
        "game_quiz_incorrect": Expression.WORRIED,
        "game_quiz_encourage": Expression.POSITIVE,
        "game_quiz_finish": Expression.POSITIVE,
        "game_quiz_rolebreak": Expression.POSITIVE,
    }.get(event)
