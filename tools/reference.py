#!/usr/bin/env python3
"""Reference implementation of the blackjack-crush engine, in Python.

This is the parity oracle: it implements the same cards, PRNG, shuffle,
round state machine, payouts and basic strategy as src/blackjack.crush, so the
committed table tests/data/reference_cases.crush can be regenerated (and
checked) without trusting the Crush implementation to grade itself.

    python3 tools/reference.py --check    # compare with the committed table
    python3 tools/reference.py --write    # regenerate the committed table

Only the standard library is used, and every number is an integer: Crush adds
integers with overflow checks, so the PRNG below keeps every product below
2^63.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "reference_cases.crush"

RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
SUITS = ["S", "H", "D", "C"]
MODULUS = 2147483648  # 2^31


# --- cards -----------------------------------------------------------------


def card(rank, suit):
    return {"rank": rank, "suit": suit}


def card_value(c):
    if c["rank"] == "A":
        return 1
    if c["rank"] in ("10", "J", "Q", "K"):
        return 10
    return int(c["rank"])


def is_ace(c):
    return c["rank"] == "A"


def card_text(c):
    return c["rank"] + c["suit"]


def hand_value(cards):
    hard = sum(card_value(c) for c in cards)
    aces = sum(1 for c in cards if is_ace(c))
    total = hard
    soft = False
    if aces > 0 and hard + 10 <= 21:
        total = hard + 10
        soft = True
    return {"total": total, "soft": soft}


def is_blackjack(cards):
    return len(cards) == 2 and hand_value(cards)["total"] == 21


def is_bust(cards):
    return hand_value(cards)["total"] > 21


# --- PRNG and shoe ---------------------------------------------------------


def rng_next(state):
    s = state % MODULUS
    return (s * 1103515245 + 12345) % MODULUS


def rng_index(state, bound):
    return (state // 65536) % bound


def new_deck():
    return [card(r, s) for r in RANKS for s in SUITS]


def new_shoe(decks):
    shoe = []
    for _ in range(decks):
        shoe.extend(new_deck())
    return shoe


def shuffle(cards, seed):
    out = list(cards)
    state = seed
    i = len(out) - 1
    while i > 0:
        state = rng_next(state)
        j = rng_index(state, i + 1)
        out[i], out[j] = out[j], out[i]
        i -= 1
    return out


# --- rules, state ----------------------------------------------------------


def default_rules():
    return {
        "decks": 6,
        "hit_soft_17": False,
        "double_allowed": True,
        "blackjack_num": 3,
        "blackjack_den": 2,
    }


def rules(overrides=None):
    rl = default_rules()
    rl.update(overrides or {})
    return rl


CUT_CARD = 20


class Table:
    """The state map: bankroll, rules and the shoe being dealt from."""

    def __init__(self, seed, bankroll, table_rules):
        self.seed = seed
        self.bankroll = bankroll
        self.rules = table_rules
        self.shoe = []
        self.pos = 0

    def reshuffle(self):
        self.seed = rng_next(self.seed)
        self.shoe = shuffle(new_shoe(self.rules["decks"]), self.seed)
        self.pos = 0

    def draw(self):
        if len(self.shoe) - self.pos < CUT_CARD:
            self.reshuffle()
        c = self.shoe[self.pos]
        self.pos += 1
        return c


def new_state(seed, bankroll, table_rules):
    return Table(seed, bankroll, table_rules)


# --- rounds ----------------------------------------------------------------


def error_map(message, round_=None):
    return {"ok": False, "error": "blackjack: " + message, "round": round_}


def new_round(state, bet):
    if bet <= 0:
        return error_map("the bet must be positive")
    if bet > state.bankroll:
        return error_map("the bet is larger than the bankroll")
    p1 = state.draw()
    d1 = state.draw()
    p2 = state.draw()
    d2 = state.draw()
    round_ = {
        "ok": True,
        "error": "",
        "state": state,
        "rules": state.rules,
        "bet": bet,
        "player": [p1, p2],
        "dealer": [d1, d2],
        "phase": "player",
        "dealer_revealed": False,
        "dealer_done": False,
        "doubled": False,
        "outcome": "",
        "payout": 0,
        "message": "",
    }
    round_["message"] = (
        "Player %d vs dealer %s." % (hand_value(round_["player"])["total"], card_text(round_["dealer"][0]))
    )
    if is_blackjack(round_["player"]) or is_blackjack(round_["dealer"]):
        round_["phase"] = "dealer"
        round_["dealer_revealed"] = True
        round_["dealer_done"] = True
        return settle(round_)
    return round_


def actions(round_):
    if not round_["ok"] or round_["phase"] != "player":
        return []
    legal = ["hit", "stand"]
    if len(round_["player"]) == 2 and round_["rules"]["double_allowed"]:
        if round_["bet"] * 2 <= round_["state"].bankroll:
            legal.append("double")
    return legal


def allowed(round_, action):
    return action in actions(round_)


def apply(round_, action):
    if not round_["ok"]:
        return round_
    if not allowed(round_, action):
        if round_["phase"] != "player":
            return error_map("the round is not open for the player", round_)
        return error_map("'%s' is not available here" % action, round_)
    if action == "stand":
        round_["phase"] = "dealer"
        round_["message"] = "Player stands on %d." % hand_value(round_["player"])["total"]
        return round_
    if action == "double":
        round_["bet"] = round_["bet"] * 2
        round_["doubled"] = True
        extra = round_["state"].draw()
        round_["player"].append(extra)
        round_["phase"] = "dealer"
        round_["message"] = "Doubled on %s for %d." % (card_text(extra), hand_value(round_["player"])["total"])
        return round_
    extra = round_["state"].draw()
    round_["player"].append(extra)
    hand = hand_value(round_["player"])
    if hand["total"] > 21:
        round_["phase"] = "dealer"
        round_["message"] = "Bust on %s with %d." % (card_text(extra), hand["total"])
        return round_
    if hand["total"] == 21:
        round_["phase"] = "dealer"
        round_["message"] = "21 on %s — standing pat." % card_text(extra)
        return round_
    round_["message"] = "Hit %s for %d." % (card_text(extra), hand["total"])
    return round_


def dealer_play(round_):
    if not round_["ok"]:
        return round_
    if round_["phase"] == "player":
        return error_map("the dealer waits for the player", round_)
    if round_["dealer_done"]:
        return round_
    round_["dealer_revealed"] = True
    round_["dealer_done"] = True
    if is_bust(round_["player"]) or is_blackjack(round_["player"]):
        round_["message"] = "Dealer shows %s." % " ".join(card_text(c) for c in round_["dealer"])
        return round_
    while True:
        hand = hand_value(round_["dealer"])
        stands = hand["total"] >= 17
        if hand["total"] == 17 and hand["soft"] and round_["rules"]["hit_soft_17"]:
            stands = False
        if stands:
            round_["message"] = "Dealer stands on %d." % hand["total"]
            return round_
        extra = round_["state"].draw()
        round_["dealer"].append(extra)
        if hand_value(round_["dealer"])["total"] > 21:
            round_["message"] = "Dealer busts on %s with %d." % (
                card_text(extra),
                hand_value(round_["dealer"])["total"],
            )
            return round_


def settle(round_):
    if not round_["ok"]:
        return round_
    if round_["phase"] == "settled":
        return round_
    if round_["phase"] == "player":
        return error_map("settle needs the player's decision first", round_)
    done = dealer_play(round_)
    player_hand = hand_value(done["player"])
    dealer_hand = hand_value(done["dealer"])
    player_natural = is_blackjack(done["player"])
    dealer_natural = is_blackjack(done["dealer"])
    outcome = ""
    payout = 0
    if player_natural and dealer_natural:
        outcome = "push"
    elif player_natural:
        outcome = "blackjack"
        payout = done["bet"] * done["rules"]["blackjack_num"] // done["rules"]["blackjack_den"]
    elif dealer_natural:
        outcome = "lose"
        payout = -done["bet"]
    elif player_hand["total"] > 21:
        outcome = "lose"
        payout = -done["bet"]
    elif dealer_hand["total"] > 21:
        outcome = "win"
        payout = done["bet"]
    elif player_hand["total"] > dealer_hand["total"]:
        outcome = "win"
        payout = done["bet"]
    elif player_hand["total"] < dealer_hand["total"]:
        outcome = "lose"
        payout = -done["bet"]
    else:
        outcome = "push"
    done["outcome"] = outcome
    done["payout"] = payout
    done["phase"] = "settled"
    done["state"].bankroll += payout
    if outcome == "blackjack":
        done["message"] = "Blackjack! Pays %d." % payout
    elif outcome == "win":
        done["message"] = "Player wins %d to %d." % (player_hand["total"], dealer_hand["total"])
    elif outcome == "lose":
        done["message"] = "Dealer wins %d to %d." % (dealer_hand["total"], player_hand["total"])
    else:
        done["message"] = "Push at %d." % player_hand["total"]
    return done


# --- basic strategy --------------------------------------------------------


def basic_strategy(round_):
    legal = actions(round_)
    if not legal:
        return ""
    hand = hand_value(round_["player"])
    total = hand["total"]
    soft = hand["soft"]
    up = card_value(round_["dealer"][0])
    low = 2 <= up <= 6
    mid = 3 <= up <= 6
    action = "hit"
    if soft:
        if total >= 19:
            action = "stand"
        elif total == 18:
            if low:
                action = "double"
            elif up in (7, 8):
                action = "stand"
            else:
                action = "hit"
        elif total == 17:
            if mid:
                action = "double"
        elif total >= 15:
            if 4 <= up <= 6:
                action = "double"
        elif total >= 13:
            if up in (5, 6):
                action = "double"
    elif total >= 17:
        action = "stand"
    elif total >= 13:
        if low:
            action = "stand"
    elif total == 12:
        if 4 <= up <= 6:
            action = "stand"
    elif total == 11:
        action = "double"
    elif total == 10:
        if up <= 9:
            action = "double"
    elif total == 9:
        if mid:
            action = "double"
    if action not in legal:
        if "hit" in legal:
            return "hit"
        return "stand"
    return action


def self_play(state, rounds, bet):
    start = state.bankroll
    wins = losses = pushes = blackjacks = played = 0
    exhausted = False
    while played < rounds and not exhausted:
        if state.bankroll <= 0:
            exhausted = True
            break
        wager = min(bet, state.bankroll)
        round_ = new_round(state, wager)
        while True:
            choice = basic_strategy(round_)
            if choice == "":
                break
            apply(round_, choice)
        done = settle(round_)
        if done["outcome"] == "blackjack":
            blackjacks += 1
            wins += 1
        elif done["outcome"] == "win":
            wins += 1
        elif done["outcome"] == "lose":
            losses += 1
        else:
            pushes += 1
        played += 1
    return {
        "rounds": played,
        "wins": wins,
        "losses": losses,
        "pushes": pushes,
        "blackjacks": blackjacks,
        "exhausted": exhausted,
        "start": start,
        "bankroll": state.bankroll,
        "net": state.bankroll - start,
    }


# --- the parity table ------------------------------------------------------


def hand_cases():
    """Every unordered pair of ranks, plus aces and long hands."""
    rows = []
    for i, r1 in enumerate(RANKS):
        for r2 in RANKS[i:]:
            cards = [card(r1, SUITS[i % 4]), card(r2, SUITS[(i + 1) % 4])]
            hv = hand_value(cards)
            rows.append({"cards": cards, "total": hv["total"], "soft": hv["soft"]})
    extra = [
        ["A", "S"],
        ["A", "H"],
        ["A", "D"],
        ["A", "C"],
        ["A", "S", "A", "H", "A", "D"],
        ["A", "S", "A", "H", "A", "D", "A", "C"],
        ["A", "S", "9", "H", "5", "D"],
        ["K", "S", "9", "H", "5", "D"],
        ["2", "S", "3", "H", "4", "D", "5", "C", "6", "S"],
        ["10", "S", "10", "H", "10", "D", "10", "C"],
    ]
    for flat in extra:
        cards = [card(flat[k], SUITS[k % 4]) for k in range(0, len(flat), 2)]
        hv = hand_value(cards)
        rows.append({"cards": cards, "total": hv["total"], "soft": hv["soft"]})
    return rows


SHUFFLE_CASES = [
    (1, 1),
    (1, 7),
    (1, 42),
    (1, 12345),
    (1, 2147483647),
    (2, 99),
]


def shuffle_cases():
    rows = []
    for decks, seed in SHUFFLE_CASES:
        order = [card_text(c) for c in shuffle(new_shoe(decks), seed)]
        rows.append({"decks": decks, "seed": seed, "order": order})
    return rows


SELFPLAY = {"seed": 7, "bankroll": 10000, "rounds": 2000, "bet": 10}


def selfplay_case():
    state = new_state(SELFPLAY["seed"], SELFPLAY["bankroll"], rules({}))
    summary = self_play(state, SELFPLAY["rounds"], SELFPLAY["bet"])
    return dict(SELFPLAY, summary=summary)


# --- emitting and checking -------------------------------------------------


def crush_literal(value):
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(value, list):
        return "[" + ", ".join(crush_literal(v) for v in value) + "]"
    keys = list(value)
    return "{" + ", ".join(crush_literal(k) + ": " + crush_literal(value[k]) for k in keys) + "}"


def emit():
    hands = hand_cases()
    shuffles = shuffle_cases()
    play = selfplay_case()
    out = []
    out.append("// Generated by tools/reference.py — do not edit by hand.")
    out.append("//")
    out.append("// The Python twin of the engine (same PRNG, shuffle, hand values,")
    out.append("// payouts and basic strategy) produced this table; tests/test_blackjack.crush")
    out.append("// replays it against src/blackjack.crush. Regenerate with")
    out.append("//   python3 tools/reference.py --write")
    out.append("")
    # Crush wants a list literal on one line, so the table is built with push.
    out.append("pub fn hand_cases() {")
    out.append("    let rows = []")
    for row in hands:
        out.append("    rows.push(" + crush_literal(row) + ")")
    out.append("    return rows")
    out.append("}")
    out.append("")
    out.append("pub fn shuffle_cases() {")
    out.append("    let rows = []")
    for row in shuffles:
        out.append("    rows.push(" + crush_literal(row) + ")")
    out.append("    return rows")
    out.append("}")
    out.append("")
    out.append("pub fn selfplay_case() {")
    out.append("    return " + crush_literal(play))
    out.append("}")
    out.append("")
    return "\n".join(out)


def check():
    committed = DATA.read_text() if DATA.exists() else ""
    fresh = emit()
    if committed.strip() != fresh.strip():
        print("MISMATCH: tests/data/reference_cases.crush is stale; run --write", file=sys.stderr)
        return 1
    print("reference_cases.crush is up to date (%d hand rows, %d shuffle rows)" % (len(hand_cases()), len(shuffle_cases())))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true", help="regenerate the committed parity table")
    group.add_argument("--check", action="store_true", help="verify the committed table is current")
    group.add_argument("--json", action="store_true", help="print the self-play summary as JSON")
    args = parser.parse_args()
    if args.write:
        DATA.parent.mkdir(parents=True, exist_ok=True)
        DATA.write_text(emit())
        print("wrote", DATA.relative_to(ROOT))
        return 0
    if args.json:
        print(json.dumps(selfplay_case()))
        return 0
    return check()


if __name__ == "__main__":
    sys.exit(main())
