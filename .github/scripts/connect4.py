#!/usr/bin/env python3
"""Connect four: the profile's visitors against an AI.

Visitors vote for a column by clicking it in the README, which opens an issue.
Once a day the most voted column is played and the AI answers right away.
No votes, no move.

    connect4.py vote LOGIN TITLE   record a vote, print the reply for the issue
    connect4.py play               play the day's move (if anyone voted)
    connect4.py render             only redraw the SVGs
"""

import json
import os
import re
import sys
from urllib.parse import quote

from generate_profile import FAKE, USERNAME, W, svg, t, write

STATE = os.path.join(os.path.dirname(__file__), "..", "..", "game", "connect4.json")
COLS, ROWS = 7, 6
HUMAN, AI = "c", "a"
DEPTH = 5           # AI look-ahead in plies: strong but beatable by a careful crowd
PLAY_TIME = "12:00 UTC"
TITLE_RE = re.compile(r"^\s*connect4:\s*column\s+([1-7])\s*$", re.I)


# --- state ----------------------------------------------------------------

def new_game(state):
    state["game"] += 1
    state["board"] = [[] for _ in range(COLS)]   # each column, bottom up
    state["votes"] = []                          # [login, column], in vote order
    state["moves"] = []                          # [who, column]
    if state["game"] % 2 == 0:                   # the AI opens every other game
        ai_move(state)


def load():
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as fh:
            return json.load(fh)
    state = {"game": 0, "score": {"community": 0, "ai": 0, "draw": 0}, "players": {}, "last": None}
    new_game(state)
    return state


def save(state):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=1)
        fh.write("\n")


# --- rules ----------------------------------------------------------------

def grid(board):
    return [[col[r] if r < len(col) else None for col in board] for r in range(ROWS)]


def lines4():
    """Every run of four cells on the board."""
    for r in range(ROWS):
        for c in range(COLS):
            for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
                cells = [(r + k * dr, c + k * dc) for k in range(4)]
                if all(0 <= y < ROWS and 0 <= x < COLS for y, x in cells):
                    yield cells


LINES = list(lines4())


def winner(board):
    g = grid(board)
    for cells in LINES:
        first = g[cells[0][0]][cells[0][1]]
        if first and all(g[y][x] == first for y, x in cells[1:]):
            return first
    return None


def legal(board):
    return [c for c in range(COLS) if len(board[c]) < ROWS]


# --- AI: negamax with alpha-beta ------------------------------------------

def heuristic(board, me):
    g, you = grid(board), HUMAN if me == AI else AI
    score = 3 * sum(1 for r in range(ROWS) if g[r][3] == me)
    for cells in LINES:
        window = [g[y][x] for y, x in cells]
        mine, theirs = window.count(me), window.count(you)
        if mine and theirs:
            continue
        score += {2: 2, 3: 5}.get(mine, 0) - {2: 2, 3: 8}.get(theirs, 0)
    return score


def negamax(board, depth, alpha, beta, me):
    you = HUMAN if me == AI else AI
    moves = sorted(legal(board), key=lambda c: abs(c - 3))  # centre first: better pruning
    if not moves:
        return 0, None
    if depth == 0:
        return heuristic(board, me), None
    best = (-10**9, moves[0])
    for c in moves:
        board[c].append(me)
        if winner(board) == me:
            value = 10**6 + depth  # win sooner rather than later
        else:
            value = -negamax(board, depth - 1, -beta, -alpha, you)[0]
        board[c].pop()
        if value > best[0]:
            best = (value, c)
        alpha = max(alpha, value)
        if alpha >= beta:
            break
    return best


def ai_move(state):
    _, col = negamax(state["board"], DEPTH, -10**9, 10**9, AI)
    if col is not None:
        state["board"][col].append(AI)
        state["moves"].append([AI, col])


def finish(state):
    """End the game if it is over; return a sentence about it, or None."""
    win = winner(state["board"])
    if not win and legal(state["board"]):
        return None
    result = {HUMAN: "community", AI: "ai"}.get(win, "draw")
    state["score"][result] += 1
    state["last"] = {"game": state["game"], "result": result, "moves": len(state["moves"])}
    new_game(state)
    return {"community": "The community won!", "ai": "The AI won.", "draw": "It's a draw."}[result]


# --- commands --------------------------------------------------------------

def tally(state):
    counts = [0] * COLS
    for _, c in state["votes"]:
        counts[c] += 1
    return counts


def vote(state, login, title):
    match = TITLE_RE.match(title)
    if not match:
        return f"@{login} I could not read a column in this title. Use the links on the profile."
    col = int(match.group(1)) - 1
    if col not in legal(state["board"]):
        return f"@{login} column {col + 1} is full, pick another one."
    state["votes"] = [v for v in state["votes"] if v[0] != login] + [[login, col]]
    state["players"][login] = state["players"].get(login, 0) + 1
    n = tally(state)[col]
    return (f"@{login} vote recorded for column **{col + 1}** ({n} vote{'s' if n > 1 else ''} there). "
            f"The most voted column is played every day at {PLAY_TIME}, then the AI answers. "
            f"Open a new issue to change your vote before then.")


def play(state):
    counts = tally(state)
    choices = [c for c in legal(state["board"]) if counts[c]]
    if not choices:
        return "no votes, no move"
    first_vote = {c: i for i, (_, c) in reversed(list(enumerate(state["votes"])))}
    col = max(choices, key=lambda c: (counts[c], -first_vote[c]))  # ties: the earliest voted
    state["board"][col].append(HUMAN)
    state["moves"].append([HUMAN, col])
    state["votes"] = []
    log = f"community played column {col + 1} ({counts[col]} vote{'s' if counts[col] > 1 else ''})"
    end = finish(state)
    if not end:
        ai_move(state)
        log += f", ai answered column {state['moves'][-1][1] + 1}"
        end = finish(state)
    return log + (f". {end}" if end else "")


# --- drawing ---------------------------------------------------------------

COL_W, CELL, R = 34, 30, 10   # each column is its own linked image in the README


def issue_link(col):
    title = quote(f"connect4: column {col + 1}")
    body = quote("Just submit: your vote is counted and this issue closes by itself. "
                 "The most voted column is played once a day, then the AI answers.")
    return f"https://github.com/{USERNAME}/{USERNAME}/issues/new?title={title}&body={body}"


def render(state):
    board, counts = state["board"], tally(state)
    last = tuple(state["moves"][-1]) if state["moves"] else None
    cx, top = COL_W / 2, 16
    height = top + ROWS * CELL + 18
    for c in range(COLS):
        col = board[c]
        body = t(counts[c], cx, 10, "tx", 9, anchor="middle") if counts[c] else ""
        for r in range(ROWS):
            cy = top + (ROWS - r - 0.5) * CELL
            who = col[r] if r < len(col) else None
            if who == HUMAN:
                body += f'<circle cx="{cx}" cy="{cy}" r="{R}" class="dot"/>'
            elif who == AI:
                body += f'<circle cx="{cx}" cy="{cy}" r="{R - 1.5}" class="st" stroke-width="3"/>'
            else:
                body += f'<circle cx="{cx}" cy="{cy}" r="{R}" class="tn"/>'
            if who and last == (who, c) and r == len(col) - 1:
                body += f'<circle cx="{cx}" cy="{cy}" r="2.5" class="hi"/>'
        body += t(c + 1, cx, height - 4, "mu", 9, anchor="middle")
        write(f"connect4-{c}.svg", svg(height, body).replace(f'width="{W}"', f'width="{COL_W}"')
              .replace(f'viewBox="0 0 {W} ', f'viewBox="0 0 {COL_W} '))

    s, n = state["score"], len(state["votes"])
    # lay the score line out from its centre: ● community 3 · ai 5 ○
    left, right = f"community {s['community']}", f"ai {s['ai']}"
    cw = 6.6  # px per character at 11px
    mid = W / 2
    head = (f'<circle cx="{mid - 14 - len(left) * cw - 10:.0f}" cy="10" r="4.5" class="dot"/>'
            f'{t(left, mid - 10, 14, "hi", 11, 600, "end")}{t("·", mid, 14, "mu", 11, anchor="middle")}'
            f'{t(right, mid + 10, 14, "hi", 11, 600)}'
            f'<circle cx="{mid + 14 + len(right) * cw + 6:.0f}" cy="10" r="3.5" class="st" stroke-width="2"/>')
    info = (f"game {state['game']} · {n} vote{'s' if n != 1 else ''} today · "
            f"click a column · played daily at {PLAY_TIME} · no votes, no move")
    # who voted today, latest first, as many as fit on one line
    names, shown = [f"{login} → {c + 1}" for login, c in reversed(state["votes"])], []
    for name in names:
        if len(" · ".join(shown + [name])) > 100:
            break
        shown.append(name)
    voters = " · ".join(shown) + (f" · +{len(names) - len(shown)}" if len(shown) < len(names) else "")
    voters = voters or "no votes yet today"
    write("connect4.svg", svg(50, head + t(voters, mid, 30, "tx" if names else "mu", 9, anchor="middle")
                              + t(info, mid, 46, "mu", 9, anchor="middle")))


def fake_state():
    """A game in progress with votes, for `make preview`: nothing is saved."""
    state = {"game": 9, "score": {"community": 3, "ai": 5, "draw": 1}, "players": {}, "last": None}
    new_game(state)
    for i, login in enumerate(("octocat", "ada", "linus", "grace", "ken", "ada", "dennis", "bjarne")):
        vote(state, login, f"connect4: column {(3, 2, 4, 3, 5, 3, 1, 4)[i]}")
        if i in (1, 3, 5):
            play(state)
    return state


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "render"
    if FAKE:
        render(fake_state())
        return
    state = load()
    if cmd == "vote":
        print(vote(state, sys.argv[2], sys.argv[3]))
    elif cmd == "play":
        print(play(state), file=sys.stderr)
    save(state)
    render(state)


if __name__ == "__main__":
    main()
