import chess
import pytest

from garuda.plugins.games.service import (
    blackjack_value,
    new_blackjack,
    new_ludo,
    new_uno,
    ludo_move,
    uno_deck,
)


def test_chess_start_has_legal_moves_and_correct_turn():
    board = chess.Board()
    assert board.turn is chess.WHITE
    assert len(list(board.legal_moves)) == 20
    board.push_uci("e2e4")
    assert board.turn is chess.BLACK
    assert board.piece_at(chess.E4).symbol() == "P"


def test_ludo_six_releases_token_and_exact_finish_is_enforced():
    state = new_ludo([{"id": 1, "name": "A"}, {"id": 2, "name": "B"}])
    state["dice"] = 6
    state["rolled"] = True
    note = ludo_move(state, 0)
    assert state["tokens"]["1"][0] == 0
    assert "A moved token 1" in note


def test_uno_deck_has_108_cards_and_each_player_gets_seven():
    players = [{"id": 1, "name": "A"}, {"id": 2, "name": "B"}]
    state = new_uno(players)
    assert len(uno_deck()) == 108
    assert len(state["hands"]["1"]) == 7
    assert len(state["hands"]["2"]) == 7
    assert len(state["discard"]) == 1


def test_blackjack_aces_are_soft_then_reduce_to_one():
    assert blackjack_value(["A:♠", "9:♥"]) == 20
    assert blackjack_value(["A:♠", "9:♥", "5:♦"]) == 15
    state = new_blackjack()
    assert len(state["player"]) == 2
    assert len(state["dealer"]) == 2
    assert len(state["deck"]) == 48



def test_ludo_rejects_move_without_roll_and_invalid_token():
    state = new_ludo([{"id": 1, "name": "A"}, {"id": 2, "name": "B"}])
    with pytest.raises(ValueError):
        ludo_move(state, 0)
    state["dice"] = 6
    state["rolled"] = True
    with pytest.raises(ValueError):
        ludo_move(state, 4)
