from __future__ import annotations

import json
import random
import uuid
from typing import Any

import aiosqlite
import chess


class GameStore:
    def __init__(self, database_path: str):
        self.database_path = database_path

    async def create(self, chat_id: int, game_type: str, state: dict[str, Any], status: str = "waiting") -> str:
        game_id = uuid.uuid4().hex[:10]
        async with aiosqlite.connect(self.database_path) as db:
            await db.execute(
                "UPDATE game_sessions SET status='finished', updated_at=CURRENT_TIMESTAMP "
                "WHERE chat_id=? AND game_type=? AND status IN ('waiting','active')",
                (chat_id, game_type),
            )
            await db.execute(
                "INSERT INTO game_sessions(game_id,chat_id,game_type,state_json,status) VALUES(?,?,?,?,?)",
                (game_id, chat_id, game_type, json.dumps(state, ensure_ascii=False), status),
            )
            await db.commit()
        return game_id

    async def get(self, chat_id: int, game_type: str) -> tuple[str, dict[str, Any], str] | None:
        async with aiosqlite.connect(self.database_path) as db:
            cur = await db.execute(
                "SELECT game_id,state_json,status FROM game_sessions "
                "WHERE chat_id=? AND game_type=? AND status IN ('waiting','active') "
                "ORDER BY created_at DESC LIMIT 1",
                (chat_id, game_type),
            )
            row = await cur.fetchone()
        return (row[0], json.loads(row[1]), row[2]) if row else None

    async def save(self, game_id: str, state: dict[str, Any], status: str = "active") -> None:
        async with aiosqlite.connect(self.database_path) as db:
            await db.execute(
                "UPDATE game_sessions SET state_json=?,status=?,updated_at=CURRENT_TIMESTAMP WHERE game_id=?",
                (json.dumps(state, ensure_ascii=False), status, game_id),
            )
            await db.commit()


def chess_board_text(fen: str) -> str:
    board = chess.Board(fen)
    symbols = {chess.Piece.from_symbol(s): s for s in "KQRBNPkqrbnp"}
    lines = ["♟ <b>CHESS</b>"]
    for rank in range(7, -1, -1):
        row = [str(rank + 1)]
        for file in range(8):
            piece = board.piece_at(chess.square(file, rank))
            row.append(symbols[piece] if piece else "·")
        lines.append(" ".join(row))
    lines.append("  a b c d e f g h")
    lines.append(f"Turn: {'White' if board.turn else 'Black'}")
    if board.is_check():
        lines.append("⚠️ Check!")
    if board.is_checkmate():
        lines.append("🏆 Checkmate!")
    elif board.is_stalemate() or board.is_insufficient_material() or board.can_claim_draw():
        lines.append("🤝 Draw position.")
    return "\n".join(lines)


def new_ludo(players: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "players": players,
        "turn": 0,
        "dice": None,
        "rolled": False,
        "tokens": {str(p["id"]): [-1, -1, -1, -1] for p in players},
        "winner": None,
    }


def ludo_roll(state: dict[str, Any]) -> tuple[int, str]:
    if state.get("rolled"):
        raise ValueError("Choose a token before rolling again.")
    players = state["players"]
    idx = state["turn"]
    pid = str(players[idx]["id"])
    roll = random.randint(1, 6)
    state["dice"] = roll
    state["rolled"] = True
    tokens = state["tokens"][pid]
    movable = [i for i, pos in enumerate(tokens) if (pos == -1 and roll == 6) or (0 <= pos < 57 and pos + roll <= 57)]
    if not movable:
        state["rolled"] = False
        state["dice"] = None
        state["turn"] = (idx + 1) % len(players)
        return roll, "No token can move. Turn passed."
    return roll, "Choose a token."


def ludo_move(state: dict[str, Any], token: int) -> str:
    if not state.get("rolled") or state.get("dice") is None:
        raise ValueError("Roll the dice before choosing a token.")
    if token not in range(4):
        raise ValueError("Invalid token selection.")
    player = state["players"][state["turn"]]
    pid = str(player["id"])
    roll = state["dice"]
    tokens = state["tokens"][pid]
    pos = tokens[token]
    if pos == -1:
        if roll != 6:
            raise ValueError("A token needs a six to leave its base.")
        pos = 0
    else:
        pos += roll
    if pos > 57:
        raise ValueError("Exact roll needed to reach home.")
    tokens[token] = pos
    # Simplified shared-track capture: safe squares are protected.
    if 0 <= pos < 51 and pos not in {0, 8, 13, 21, 26, 34, 39, 47}:
        absolute = (pos + state["turn"] * 13) % 52
        for other in state["players"]:
            if other["id"] == player["id"]:
                continue
            other_id = str(other["id"])
            for i, other_pos in enumerate(state["tokens"][other_id]):
                if 0 <= other_pos < 51 and (other_pos + state["players"].index(other) * 13) % 52 == absolute:
                    state["tokens"][other_id][i] = -1
    if all(x == 57 for x in tokens):
        state["winner"] = player["id"]
        return f"🏆 {player['name']} wins Ludo!"
    extra = roll == 6
    state["rolled"] = False
    state["dice"] = None
    if not extra:
        state["turn"] = (state["turn"] + 1) % len(state["players"])
    return f"{player['name']} moved token {token + 1}." + (" Roll again for six!" if extra else "")


UNO_COLORS = ["Red", "Yellow", "Green", "Blue"]
UNO_VALUES = ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "Skip", "Reverse", "Draw Two"]


def uno_deck() -> list[str]:
    deck = []
    for color in UNO_COLORS:
        deck.append(f"{color}:0")
        for value in UNO_VALUES[1:]:
            deck.extend([f"{color}:{value}", f"{color}:{value}"])
    deck.extend(["Wild", "Wild", "Wild", "Wild", "Wild Draw Four", "Wild Draw Four", "Wild Draw Four", "Wild Draw Four"])
    random.shuffle(deck)
    return deck


def new_uno(players: list[dict[str, Any]]) -> dict[str, Any]:
    deck = uno_deck()
    hands = {}
    for player in players:
        hands[str(player["id"])] = [deck.pop() for _ in range(7)]
    discard = [deck.pop()]
    while discard[-1].startswith("Wild"):
        deck.insert(0, discard.pop())
        discard.append(deck.pop())
    return {"players": players, "hands": hands, "deck": deck, "discard": discard, "turn": 0, "direction": 1, "drawn": False, "winner": None}


def uno_play(state: dict[str, Any], player_id: int, card_index: int, chosen_color: str | None = None) -> str:
    players = state["players"]
    current = players[state["turn"]]
    if current["id"] != player_id:
        raise ValueError("Not your turn.")
    hand = state["hands"][str(player_id)]
    if card_index < 0 or card_index >= len(hand):
        raise ValueError("Invalid card selection.")
    card = hand[card_index]
    top = state["discard"][-1]
    color, value = (card.split(":", 1) if ":" in card else ("Wild", card))
    top_color, top_value = (top.split(":", 1) if ":" in top else ("Wild", top))
    active_color = state.get("chosen_color") or top_color
    if color != "Wild" and color != active_color and value != top_value:
        raise ValueError("Play a matching colour, number/action, or wild card.")
    if value == "Wild Draw Four" and any(c.startswith(active_color + ":") for c in hand):
        raise ValueError("Wild Draw Four can only be played when you have no card of the current colour.")
    if color == "Wild":
        if chosen_color not in UNO_COLORS:
            raise ValueError("Choose a colour for the wild card.")
        state["chosen_color"] = chosen_color
        state["discard"].append(card)
    else:
        state["chosen_color"] = color
        state["discard"].append(card)
    hand.pop(card_index)
    if not hand:
        state["winner"] = player_id
        return f"🏆 {current['name']} wins UNO!"
    n = len(players)
    if value == "Reverse":
        state["direction"] *= -1
        if n == 2:
            state["turn"] = state["turn"]
        else:
            state["turn"] = (state["turn"] + state["direction"]) % n
    elif value == "Skip":
        state["turn"] = (state["turn"] + 2 * state["direction"]) % n
    else:
        state["turn"] = (state["turn"] + state["direction"]) % n
    next_id = str(players[state["turn"]]["id"])
    if value == "Draw Two":
        state["hands"][next_id].extend([uno_draw(state), uno_draw(state)])
        state["turn"] = (state["turn"] + state["direction"]) % n
    elif value == "Wild Draw Four":
        state["hands"][next_id].extend([uno_draw(state) for _ in range(4)])
        state["turn"] = (state["turn"] + state["direction"]) % n
    return f"{current['name']} played {card}."


def uno_draw(state: dict[str, Any]) -> str:
    if not state["deck"]:
        if len(state["discard"]) <= 1:
            raise ValueError("No cards left.")
        top = state["discard"][-1]
        state["deck"] = state["discard"][:-1]
        random.shuffle(state["deck"])
        state["discard"] = [top]
    return state["deck"].pop()


def blackjack_value(hand: list[str]) -> int:
    total = sum(11 if c.split(":")[0] == "A" else int(c.split(":")[0]) if c.split(":")[0].isdigit() else 10 for c in hand)
    aces = sum(c.startswith("A:") for c in hand)
    while total > 21 and aces:
        total -= 10
        aces -= 1
    return total


def new_blackjack() -> dict[str, Any]:
    deck = [f"{rank}:{suit}" for suit in ["♠", "♥", "♦", "♣"] for rank in ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]]
    random.shuffle(deck)
    return {"deck": deck, "player": [deck.pop(), deck.pop()], "dealer": [deck.pop(), deck.pop()], "status": "playing"}


def blackjack_hit(state: dict[str, Any]) -> str:
    if state["status"] != "playing":
        raise ValueError("This hand is finished.")
    state["player"].append(state["deck"].pop())
    score = blackjack_value(state["player"])
    if score > 21:
        state["status"] = "bust"
        return "💥 Bust! Dealer wins."
    return f"You drew {state['player'][-1]} ({score})."


def blackjack_stand(state: dict[str, Any]) -> str:
    if state["status"] != "playing":
        raise ValueError("This hand is finished.")
    while blackjack_value(state["dealer"]) < 17:
        state["dealer"].append(state["deck"].pop())
    p, d = blackjack_value(state["player"]), blackjack_value(state["dealer"])
    state["status"] = "finished"
    if d > 21 or p > d:
        return f"🏆 You win! {p} vs {d}."
    if p == d:
        return f"🤝 Push! {p} vs {d}."
    return f"Dealer wins: {d} vs {p}."
