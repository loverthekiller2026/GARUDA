from __future__ import annotations

import html
import json
import logging
import random

import chess
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from .service import (
    GameStore, chess_board_text, new_ludo, ludo_roll, ludo_move,
    new_uno, uno_play, uno_draw, new_blackjack, blackjack_hit,
    blackjack_stand, blackjack_value,
)

router = Router(name="games")
database_path: str | None = None
log = logging.getLogger(__name__)


def _store() -> GameStore:
    if not database_path:
        raise RuntimeError("Games database is not configured.")
    return GameStore(database_path)


def _join_keyboard(kind: str, game_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Join game", callback_data=f"games:join:{kind}:{game_id}")],
        [InlineKeyboardButton(text="▶️ Start game", callback_data=f"games:start:{kind}:{game_id}")],
    ])


def _chess_keyboard(state: dict, game_id: str) -> InlineKeyboardMarkup:
    board = chess.Board(state["fen"])
    selected = state.get("selected")
    legal_targets = set()
    if selected is not None:
        legal_targets = {m.to_square for m in board.legal_moves if m.from_square == selected}
    rows = []
    for rank in range(7, -1, -1):
        row = []
        for file in range(8):
            square = chess.square(file, rank)
            piece = board.piece_at(square)
            label = piece.unicode_symbol() if piece else ("·" if (rank + file) % 2 == 0 else " ")
            if square == selected:
                label = "🟨" + label
            elif square in legal_targets:
                label = "•" + label
            row.append(InlineKeyboardButton(text=label, callback_data=f"games:chesssq:{game_id}:{square}"))
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows + [[InlineKeyboardButton(text="Resign", callback_data=f"games:chessresign:{game_id}")]])


def _ludo_keyboard(state: dict, game_id: str) -> InlineKeyboardMarkup:
    buttons = []
    if state.get("winner") is None:
        if not state.get("rolled"):
            buttons.append([InlineKeyboardButton(text="🎲 Roll dice", callback_data=f"games:ludoroll:{game_id}")])
        else:
            pid = str(state["players"][state["turn"]]["id"])
            tokens = state["tokens"][pid]
            roll = state["dice"]
            movable = [i for i, pos in enumerate(tokens) if (pos == -1 and roll == 6) or (0 <= pos < 57 and pos + roll <= 57)]
            buttons.append([InlineKeyboardButton(text=f"Token {i+1}", callback_data=f"games:ludomove:{game_id}:{i}") for i in movable])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def _ludo_text(state: dict) -> str:
    lines = ["🎲 <b>LUDO</b>"]
    for p in state["players"]:
        tokens = state["tokens"][str(p["id"])]
        display = " ".join("🏁" if x == 57 else "🏠" if x == -1 else str(x) for x in tokens)
        lines.append(f"• {html.escape(p['name'])}: {display}")
    if state.get("winner"):
        lines.append(f"🏆 Winner: {html.escape(next(p['name'] for p in state['players'] if p['id']==state['winner']))}")
    else:
        current = state["players"][state["turn"]]
        lines.append(f"Turn: <b>{html.escape(current['name'])}</b>")
        if state.get("rolled"):
            lines.append(f"Dice: <b>{state['dice']}</b> — choose a token.")
    lines.append("Simplified Ludo rules: exact roll to finish; six grants another turn.")
    return "\n".join(lines)


def _uno_text(state: dict) -> str:
    top = state["discard"][-1]
    color = state.get("chosen_color") or (top.split(":", 1)[0] if ":" in top else "Wild")
    current = state["players"][state["turn"]]
    lines = ["🃏 <b>UNO</b>", f"Top card: <b>{html.escape(top)}</b>", f"Active colour: <b>{html.escape(color)}</b>", f"Turn: <b>{html.escape(current['name'])}</b>"]
    lines.extend(f"• {html.escape(p['name'])}: {len(state['hands'][str(p['id'])])} cards" for p in state["players"])
    if state.get("winner"):
        lines.append(f"🏆 Winner: {html.escape(next(p['name'] for p in state['players'] if p['id']==state['winner']))}")
    return "\n".join(lines)


async def _refresh_game(callback: CallbackQuery, game_id: str, kind: str, state: dict, status: str = "active") -> None:
    await _store().save(game_id, state, status)
    if not callback.message:
        return
    if kind == "chess":
        board = chess.Board(state["fen"])
        text = chess_board_text(state["fen"])
        if board.is_game_over():
            text += f"\nResult: {board.result()}"
        await callback.message.edit_text(text, reply_markup=None if board.is_game_over() else _chess_keyboard(state, game_id))
    elif kind == "ludo":
        await callback.message.edit_text(_ludo_text(state), reply_markup=_ludo_keyboard(state, game_id))
    elif kind == "uno":
        await callback.message.edit_text(_uno_text(state), reply_markup=None if state.get("winner") else InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🖐 My hand (DM)", callback_data=f"games:unohand:{game_id}")],
            [InlineKeyboardButton(text="📥 Draw card", callback_data=f"games:unodraw:{game_id}")],
        ]))


@router.message(Command("games"))
async def games_menu(message: Message) -> None:
    await message.answer(
        "🎮 <b>GARUDA ARCADE</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "<code>/chess</code> — Chess (2 players)\n"
        "<code>/ludo</code> — Ludo (2–4 players)\n"
        "<code>/uno</code> — UNO (2–6 players)\n"
        "<code>/cards</code> — Blackjack (solo vs dealer)\n\n"
        "Each multiplayer game is played with buttons in this group."
    )


@router.message(Command("chess"))
async def chess_create(message: Message) -> None:
    if message.chat.type not in {"group", "supergroup"} or not message.from_user:
        await message.answer("Chess game തുടങ്ങാൻ group-ൽ <code>/chess</code> ഉപയോഗിക്കുക.")
        return
    state = {"players": [message.from_user.id, None], "names": [message.from_user.full_name, None], "fen": chess.STARTING_FEN, "selected": None}
    game_id = await _store().create(message.chat.id, "chess", state, "waiting")
    await message.answer(
        f"♟ <b>CHESS CHALLENGE</b>\nWhite: {html.escape(message.from_user.full_name)}\nBlack player join ചെയ്യുക.\nGame ID: <code>{game_id}</code>",
        reply_markup=_join_keyboard("chess", game_id),
    )


@router.message(Command("ludo"))
async def ludo_create(message: Message) -> None:
    if message.chat.type not in {"group", "supergroup"} or not message.from_user:
        await message.answer("Ludo group-ൽ തുടങ്ങുക.")
        return
    players = [{"id": message.from_user.id, "name": message.from_user.full_name}]
    game_id = await _store().create(message.chat.id, "ludo", new_ludo(players), "waiting")
    await message.answer(f"🎲 <b>LUDO LOBBY</b>\n{html.escape(message.from_user.full_name)} created the game.\n2–4 players join ചെയ്യാം.\nGame ID: <code>{game_id}</code>", reply_markup=_join_keyboard("ludo", game_id))


@router.message(Command("uno"))
async def uno_create(message: Message) -> None:
    if message.chat.type not in {"group", "supergroup"} or not message.from_user:
        await message.answer("UNO group-ൽ തുടങ്ങുക.")
        return
    players = [{"id": message.from_user.id, "name": message.from_user.full_name}]
    state = {"players": players, "chat_id": message.chat.id}
    game_id = await _store().create(message.chat.id, "uno", state, "waiting")
    sent = await message.answer(f"🃏 <b>UNO LOBBY</b>\n{html.escape(message.from_user.full_name)} created the game.\n2–6 players join ചെയ്യാം.\nGame ID: <code>{game_id}</code>", reply_markup=_join_keyboard("uno", game_id))
    state["message_id"] = sent.message_id
    await _store().save(game_id, state, "waiting")


@router.message(Command("cards", "blackjack"))
async def cards_start(message: Message) -> None:
    if not message.from_user:
        return
    game_id = await _store().create(message.chat.id, f"cards:{message.from_user.id}", new_blackjack(), "active")
    state = (await _store().get(message.chat.id, f"cards:{message.from_user.id}"))[1]
    await message.answer(
        f"🂡 <b>BLACKJACK</b>\nYour hand: {', '.join(state['player'])} ({blackjack_value(state['player'])})\n"
        f"Dealer shows: {state['dealer'][0]}\nHit or stand?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="➕ Hit", callback_data=f"games:bjhit:{game_id}"),
            InlineKeyboardButton(text="✋ Stand", callback_data=f"games:bjstand:{game_id}"),
        ]]),
    )


@router.callback_query(F.data.startswith("games:join:"))
async def game_join(callback: CallbackQuery) -> None:
    _, _, kind, game_id = callback.data.split(":")
    if not callback.message or not callback.from_user:
        await callback.answer()
        return
    game = await _store().get(callback.message.chat.id, kind)
    if not game or game[0] != game_id or game[2] != "waiting":
        await callback.answer("This lobby is no longer open.", show_alert=True)
        return
    _, state, _ = game
    if kind == "chess":
        if callback.from_user.id == state["players"][0]:
            await callback.answer("You are already White.")
            return
        if state["players"][1] is not None:
            await callback.answer("Chess lobby is full.")
            return
        state["players"][1] = callback.from_user.id
        state["names"][1] = callback.from_user.full_name
    else:
        if any(p["id"] == callback.from_user.id for p in state["players"]):
            await callback.answer("You already joined.")
            return
        limit = 4 if kind == "ludo" else 6
        if len(state["players"]) >= limit:
            await callback.answer("Lobby is full.")
            return
        state["players"].append({"id": callback.from_user.id, "name": callback.from_user.full_name})
    await _store().save(game_id, state, "waiting")
    await callback.answer("Joined!")
    names = state["names"] if kind == "chess" else [p["name"] for p in state["players"]]
    await callback.message.edit_text(
        f"🎮 <b>{kind.upper()} LOBBY</b>\n" + "\n".join(html.escape(n or "Waiting…") for n in names) + "\nUse Start game when ready.",
        reply_markup=_join_keyboard(kind, game_id),
    )


@router.callback_query(F.data.startswith("games:start:"))
async def game_start(callback: CallbackQuery) -> None:
    _, _, kind, game_id = callback.data.split(":")
    if not callback.message:
        await callback.answer()
        return
    game = await _store().get(callback.message.chat.id, kind)
    if not game or game[0] != game_id:
        await callback.answer("Game not found.", show_alert=True)
        return
    _, state, status = game
    if status != "waiting":
        await callback.answer("This game has already started or finished.", show_alert=True)
        return
    if callback.from_user.id not in ([x for x in state["players"] if x] if kind == "chess" else [p["id"] for p in state["players"]]):
        await callback.answer("Only a player can start this game.", show_alert=True)
        return
    count = sum(bool(x) for x in state["players"]) if kind == "chess" else len(state["players"])
    if count < 2:
        await callback.answer("At least 2 players are required.", show_alert=True)
        return
    if kind == "chess":
        state["fen"] = chess.STARTING_FEN
        state["selected"] = None
        await _store().save(game_id, state, "active")
        await callback.answer("Chess started!")
        await callback.message.edit_text(chess_board_text(state["fen"]), reply_markup=_chess_keyboard(state, game_id))
    elif kind == "ludo":
        state = new_ludo(state["players"])
        await callback.answer("Ludo started!")
        await _refresh_game(callback, game_id, kind, state)
    elif kind == "uno":
        chat_id = state.get("chat_id", callback.message.chat.id)
        message_id = state.get("message_id", callback.message.message_id)
        state = new_uno(state["players"])
        state["chat_id"] = chat_id
        state["message_id"] = message_id
        await callback.answer("UNO started!")
        await _refresh_game(callback, game_id, kind, state)


@router.callback_query(F.data.startswith("games:chesssq:"))
async def chess_square(callback: CallbackQuery) -> None:
    if not callback.message:
        await callback.answer()
        return
    _, _, game_id, square_raw = callback.data.split(":")
    square = int(square_raw)
    game = await _store().get(callback.message.chat.id, "chess")
    if not game or game[0] != game_id:
        await callback.answer("This chess board has expired.", show_alert=True)
        return
    _, state, status = game
    if status != "active" or callback.from_user.id not in state["players"]:
        await callback.answer("You are not a player in this game.", show_alert=True)
        return
    board = chess.Board(state["fen"])
    is_white = state["players"].index(callback.from_user.id) == 0
    if board.turn != is_white:
        await callback.answer("Not your turn.", show_alert=True)
        return
    selected = state.get("selected")
    piece = board.piece_at(square)
    if selected is None or (piece and piece.color == board.turn):
        if not piece or piece.color != board.turn:
            await callback.answer("Select one of your pieces.")
            return
        state["selected"] = square
        await _store().save(game_id, state)
        await callback.answer()
        await callback.message.edit_reply_markup(reply_markup=_chess_keyboard(state, game_id))
        return
    move = chess.Move(selected, square)
    moving_piece = board.piece_at(selected)
    if moving_piece and moving_piece.piece_type == chess.PAWN and chess.square_rank(square) in (0, 7):
        move.promotion = chess.QUEEN
    if move not in board.legal_moves:
        state["selected"] = None
        await _store().save(game_id, state)
        await callback.answer("Illegal move.")
        await callback.message.edit_reply_markup(reply_markup=_chess_keyboard(state, game_id))
        return
    board.push(move)
    state["fen"] = board.fen()
    state["selected"] = None
    finished = board.is_game_over()
    await _store().save(game_id, state, "finished" if finished else "active")
    await callback.answer(board.san(move))
    text = chess_board_text(state["fen"])
    if finished:
        text += f"\n🏁 Result: {board.result()} — {board.outcome().termination.name.replace('_',' ').title()}"
    await callback.message.edit_text(text, reply_markup=None if finished else _chess_keyboard(state, game_id))


@router.callback_query(F.data.startswith("games:chessresign:"))
async def chess_resign(callback: CallbackQuery) -> None:
    if not callback.message:
        await callback.answer()
        return
    game_id = callback.data.rsplit(":", 1)[1]
    game = await _store().get(callback.message.chat.id, "chess")
    if not game or game[0] != game_id or callback.from_user.id not in game[1]["players"]:
        await callback.answer("This chess game has expired or you are not a player.", show_alert=True)
        return
    await _store().save(game[0], game[1], "finished")
    await callback.answer("Game resigned.")
    await callback.message.edit_text(f"♟ Chess resigned by {html.escape(callback.from_user.full_name)}. Game over.")


@router.callback_query(F.data.startswith("games:ludoroll:"))
async def ludo_dice(callback: CallbackQuery) -> None:
    game_id = callback.data.rsplit(":", 1)[1]
    if not callback.message:
        await callback.answer()
        return
    game = await _store().get(callback.message.chat.id, "ludo")
    if not game or game[0] != game_id:
        await callback.answer("Game not found.")
        return
    _, state, status = game
    if status != "active":
        await callback.answer("Ludo has not started yet.", show_alert=True)
        return
    if state["players"][state["turn"]]["id"] != callback.from_user.id:
        await callback.answer("Not your turn.", show_alert=True)
        return
    try:
        roll, note = ludo_roll(state)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await _store().save(game_id, state)
    await callback.answer(f"You rolled {roll}")
    await callback.message.edit_text(_ludo_text(state) + "\n" + note, reply_markup=_ludo_keyboard(state, game_id))


@router.callback_query(F.data.startswith("games:ludomove:"))
async def ludo_token(callback: CallbackQuery) -> None:
    _, _, _, game_id, token = callback.data.split(":")
    if not callback.message:
        await callback.answer()
        return
    game = await _store().get(callback.message.chat.id, "ludo")
    if not game or game[0] != game_id:
        await callback.answer("Game not found.")
        return
    _, state, status = game
    if status != "active":
        await callback.answer("Ludo has not started yet.", show_alert=True)
        return
    if state["players"][state["turn"]]["id"] != callback.from_user.id:
        await callback.answer("Not your turn.", show_alert=True)
        return
    try:
        note = ludo_move(state, int(token))
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await _store().save(game_id, state, "finished" if state.get("winner") else "active")
    await callback.answer("Token moved.")
    await callback.message.edit_text(_ludo_text(state) + "\n" + note, reply_markup=_ludo_keyboard(state, game_id))


@router.callback_query(F.data.startswith("games:unohand:"))
async def uno_hand(callback: CallbackQuery) -> None:
    game_id = callback.data.rsplit(":", 1)[1]
    if not callback.message:
        await callback.answer()
        return
    game = await _store().get(callback.message.chat.id, "uno")
    if not game or game[0] != game_id:
        await callback.answer("Game not found.", show_alert=True)
        return
    state = game[1]
    hand = state["hands"].get(str(callback.from_user.id))
    if hand is None:
        await callback.answer("You are not a player.", show_alert=True)
        return
    chat_id = state.get("chat_id", callback.message.chat.id)
    rows = [[InlineKeyboardButton(text=card, callback_data=f"games:unoplay:{game_id}:{chat_id}:{i}")] for i, card in enumerate(hand)]
    try:
        await callback.bot.send_message(callback.from_user.id, f"🃏 Your UNO hand in group {callback.message.chat.title or callback.message.chat.id}:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
        await callback.answer("Your hand sent in DM.")
    except Exception:
        await callback.answer("Start a private chat with GARUDA (/start), then try again.", show_alert=True)


async def _update_uno_group(bot, state: dict) -> None:
    chat_id = state.get("chat_id")
    message_id = state.get("message_id")
    if not chat_id or not message_id:
        return
    keyboard = None if state.get("winner") else InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🖐 My hand (DM)", callback_data=f"games:unohand:{state['game_id']}")],
        [InlineKeyboardButton(text="📥 Draw card", callback_data=f"games:unodraw:{state['game_id']}")],
    ])
    try:
        await bot.edit_message_text(_uno_text(state), chat_id=chat_id, message_id=message_id, reply_markup=keyboard)
    except Exception:
        log.exception("Could not update UNO group message")


@router.callback_query(F.data.startswith("games:unoplay:"))
async def uno_play_card(callback: CallbackQuery) -> None:
    _, _, _, game_id, chat_id, index = callback.data.split(":")
    game = await _store().get(int(chat_id), "uno")
    if not game or game[0] != game_id:
        await callback.answer("Game not found.", show_alert=True)
        return
    state = game[1]
    hand = state["hands"].get(str(callback.from_user.id), [])
    card_index = int(index)
    if card_index < 0 or card_index >= len(hand):
        await callback.answer("That card is no longer in your hand.", show_alert=True)
        return
    card = hand[card_index]
    if card.startswith("Wild"):
        colors = ["Red", "Yellow", "Green", "Blue"]
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=color, callback_data=f"games:unocolor:{game_id}:{chat_id}:{card_index}:{color}")]
            for color in colors
        ])
        try:
            await callback.message.answer("Choose the colour for your Wild card:", reply_markup=keyboard)
            await callback.answer()
        except Exception:
            await callback.answer("Could not open colour chooser.", show_alert=True)
        return
    try:
        note = uno_play(state, callback.from_user.id, card_index)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await _store().save(game_id, state, "finished" if state.get("winner") else "active")
    await callback.answer("Card played.")
    await callback.message.edit_reply_markup(reply_markup=None)
    await _update_uno_group(callback.bot, {**state, "game_id": game_id})


@router.callback_query(F.data.startswith("games:unocolor:"))
async def uno_choose_color(callback: CallbackQuery) -> None:
    _, _, _, game_id, chat_id, index, color = callback.data.split(":")
    game = await _store().get(int(chat_id), "uno")
    if not game or game[0] != game_id:
        await callback.answer("Game not found.", show_alert=True)
        return
    state = game[1]
    try:
        note = uno_play(state, callback.from_user.id, int(index), color)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await _store().save(game_id, state, "finished" if state.get("winner") else "active")
    await callback.answer(f"Colour: {color}")
    await callback.message.edit_reply_markup(reply_markup=None)
    await _update_uno_group(callback.bot, {**state, "game_id": game_id})


@router.callback_query(F.data.startswith("games:unodraw:"))
async def uno_draw_card(callback: CallbackQuery) -> None:
    game_id = callback.data.rsplit(":", 1)[1]
    if not callback.message:
        await callback.answer()
        return
    game = await _store().get(callback.message.chat.id, "uno")
    if not game or game[0] != game_id:
        await callback.answer("Game not found.")
        return
    state = game[1]
    if state["players"][state["turn"]]["id"] != callback.from_user.id:
        await callback.answer("Not your turn.", show_alert=True)
        return
    card = uno_draw(state)
    state["hands"][str(callback.from_user.id)].append(card)
    state["turn"] = (state["turn"] + state["direction"]) % len(state["players"])
    await _store().save(game_id, state)
    await callback.answer("Card drawn. Turn passed.")
    await callback.message.edit_text(_uno_text(state), reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🖐 My hand (DM)", callback_data=f"games:unohand:{game_id}")],
        [InlineKeyboardButton(text="📥 Draw card", callback_data=f"games:unodraw:{game_id}")],
    ]))


@router.callback_query(F.data.startswith("games:bj"))
async def blackjack_action(callback: CallbackQuery) -> None:
    if not callback.message:
        await callback.answer()
        return
    action, game_id = callback.data.rsplit(":", 1)
    game = await _store().get(callback.message.chat.id, f"cards:{callback.from_user.id}")
    if not game or game[0] != game_id:
        await callback.answer("This hand is not yours or has expired.", show_alert=True)
        return
    state = game[1]
    try:
        note = blackjack_hit(state) if action == "games:bjhit" else blackjack_stand(state)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    finished = state["status"] != "playing"
    await _store().save(game_id, state, "finished" if finished else "active")
    text = f"🂡 <b>BLACKJACK</b>\nYour hand: {', '.join(state['player'])} ({blackjack_value(state['player'])})\nDealer: {', '.join(state['dealer']) if finished else state['dealer'][0]}\n{note}"
    await callback.answer()
    await callback.message.edit_text(text, reply_markup=None if finished else InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="➕ Hit", callback_data=f"games:bjhit:{game_id}"),
        InlineKeyboardButton(text="✋ Stand", callback_data=f"games:bjstand:{game_id}"),
    ]]))
