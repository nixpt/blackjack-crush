# blackjack

Blackjack in Crush: a **zero-capability** engine, and a terminal table built on
it. Cards are plain maps, a round is a plain map, and the same code drives a
terminal, a test suite and a web page.

```crush
import blackjack { new_state, rules, new_round, view, actions, apply, settle }

fn main() {
    let state = new_state(42, 1000, rules({}))
    let round = new_round(state, 10)
    let snapshot = view(round)          // what a UI would draw
    let round2 = apply(round, "stand")
    let done = settle(round2)           // plays the dealer, pays out
    print(done.outcome)                 // win | lose | push | blackjack
    print(done.state.bankroll)
}
```

## The rules

- Six decks, dealer **stands on soft 17** (S17), blackjack pays **3:2**, double
  on any first two cards.
- No splits and no insurance in 0.1.0.
- Aces count 11 while the hand is at or below 21, otherwise 1.
- A natural (two-card 21) is checked before the player acts: both naturals push,
  a player natural pays 3:2, a dealer natural beats anything but a natural.
- A player who busts loses without the dealer drawing; the dealer's hole card
  is still shown.

Override the table with `rules({...})`:

| key | default | meaning |
| --- | --- | --- |
| `decks` | `6` | decks in the shoe |
| `hit_soft_17` | `false` | dealer hits soft 17 (H17) |
| `double_allowed` | `true` | offer `double` on the first two cards |
| `blackjack_num`, `blackjack_den` | `3`, `2` | blackjack profit is `bet * num / den` |

## The API

**Cards.** `ranks()`, `suits()`, `card(rank, suit)`, `card_value(c)`,
`is_ace(c)`, `card_text(c)` (`"AS"`, `"10H"`), `card_unicode(c)` (`"A♠"`),
`hand_text(cards)` (`"AS 10H"`).

**Hands.** `hand_value(cards)` → `{"total", "soft"}`, `is_blackjack(cards)`,
`is_bust(cards)`.

**Shoe.** `new_deck()`, `new_shoe(decks)`, `shuffle(cards, seed)` (a new list;
the input is untouched), `rng_next(state)`.

**Table.** `default_rules()`, `rules(overrides)`, `new_state(seed, bankroll,
rules)`.

**Round.** `new_round(state, bet)` deals and returns a round map, or an error
map when the bet is not a whole amount the bankroll covers.

```crush
actions(round)        // ["hit", "stand", "double"] while the player decides
apply(round, "hit")   // the same round, advanced; error map if the move is illegal
dealer_play(round)    // reveal the hole card and draw to 17
settle(round)         // dealer_play if needed, then pay: outcome + payout
basic_strategy(round) // the chart below, as an action name
self_play(state, rounds, bet) // summary for --auto and the reference test
```

`apply()` and `dealer_play()` mutate the round map they are given and return
it, so a caller can either thread the result or keep the object. `settle()`
moves the bankroll in the state map by the net payout (`win +bet`, `lose -bet`,
`push 0`, `blackjack +bet*3/2`), sets `outcome` and `payout`, and is idempotent.

**Errors, never throws.** A move that the rules do not allow comes back as
`{"ok": false, "error": "blackjack: ...", "round": <the round>}`. A round has
`"ok": true`; check `ok` before anything else.

**`view(round)`** is for front ends (a terminal, or the `ui/` capsule, see
below). It returns a plain map with no references into the engine:

```
{
  ok, phase, bet, doubled, bankroll, actions, outcome, payout, message,
  player: { cards: [{rank, suit, text, unicode}], total, soft, blackjack, bust },
  dealer: { cards: [...], hidden, visible_total, total, soft, blackjack },
  rules:  { decks, hit_soft_17, blackjack_pays }
}
```

While the hole card is hidden, `dealer.cards` holds only the up card,
`dealer.hidden` is `true` and `dealer.total` is `null` — a UI cannot leak the
hole card by accident. `dealer.visible_total` is the up card's value (11 for an
ace). After the dealer plays, `hidden` is `false` and `total` is set.

## The shoe and the PRNG

`shuffle()` is Fisher-Yates, seeded. The generator is the classic 31-bit LCG
`state = (state * 1103515245 + 12345) mod 2^31` — POSIX `rand()`'s — because
every intermediate stays below 2^63 and Crush's arithmetic is checked. Its low
bits are weak, so indices use bits 16..30 (`state / 65536`) instead of the raw
value. It is not cryptographic; it is there so that seed N always deals the
same shoe, on every host, forever. Reproducible shoes for a game are the whole
requirement — the generator is not suitable for real-money play or anything
security-sensitive.

The shoe is reshuffled when fewer than 20 cards remain; the reshuffle advances
the same generator once, so a whole session is one stream:

```crush
let state = new_state(7, 1000, rules({}))
// every round dealt from this state is reproducible from seed 7
```

`tools/reference.py` implements the same generator, shuffle, hand values,
payouts and strategy in Python. `python3 tools/reference.py --check` fails if
the committed table in `tests/data/reference_cases.crush` is stale.

## Basic strategy

Six decks, S17, no splits, double whenever the table and the bankroll allow it:

- **Hard 17+** stand; **13–16** stand against 2–6, hit otherwise; **12** stands
  against 4–6; **11** double; **10** doubles against 2–9; **9** doubles against
  3–6; **8 or less** hits.
- **Soft 19+** stand; **soft 18** doubles against 2–6, stands against 7–8, hits
  against 9–A; **soft 17** doubles against 3–6; **soft 15–16** doubles against
  4–6; **soft 13–14** doubles against 5–6; a pair of aces (soft 12) hits.
- When doubling is not allowed, the chart falls back to the hit it would have
  used.

## The app

```sh
crush-pkg run                         # from app/: interactive table
crush-pkg run -- --seed 7             # reproducible shoes
crush-pkg run -- --auto 2000          # basic-strategy self-play + summary
crush-pkg run -- --decks 1 --h17      # single deck, dealer hits soft 17
```

Or straight from the repository root:

```sh
crush-run run -L src app/main.crush -- --auto 2000 --max-steps 50000000
```

A long `--auto` run needs more than the default one-million-step quota, so
pass `--max-steps` to `crush-run` (`crush-pkg run -- --max-steps 50000000 ...`
works the same way).

Interactive play reads lines: a bet (empty keeps the previous bet, `0` or `q`
leaves), then `h`/`hit`, `s`/`stand`, `d`/`double`. Piping input works too: the
app reads with `io.read_line()`, which answers `null` at end of input, so a
closed stdin or a pipe that runs out leaves the table and prints the closing
summary instead of playing on. `--auto` reports the rounds it actually played,
and says so when the bankroll ran out before the requested count.

```
  +----------------------------------------
  | bankroll 500    bet 20
  |
  | dealer   6H  [hidden]  6
  |
  | player   8D  10C  = 18
  +----------------------------------------
  [hit]  [stand]  [double]
```

## The UI (`ui/`)

A window version of the table, on crush-gui's `ui.*` API. It draws `view(round)`
as HTML (arniko's colours and `arniko-btn` classes, cards laid out with inline
styles), calls `ui.render()` after every move and loops on `ui.next_event()`.
It needs a Crush built from crush-ast main (0.13) with the `crush-gui` crate;
`ui.*` is granted with `--ui`.

crush-gui does not resolve `import`, so compile the program with the library on
the search path, then run the blob:

```sh
crushc ui/src/main.crush -L src -o blackjack-ui.cvm1
crush-gui run blackjack-ui.cvm1 --ui -- --seed 7
```

Program arguments after `--`: `--seed N` (default 42), `--bankroll N` (500),
`--bet N` (10), `--decks N` (6), `--h17`.

The Deal, Hit, Stand and Double buttons are the moves; only the actions the
library allows are enabled (`actions(round)`), and a move that is not allowed
is refused with a notice. The bet box takes a whole amount; Enter in it deals.

| key | does |
| --- | --- |
| `Enter` (in the bet box) | deal |
| `ArrowUp` | hit |
| `ArrowDown` | stand |
| `ArrowRight` | double |
| `Escape` | leave the table |

Key names are the browser's (`event.key`). The program also maps `h`, `s`, `d`
and a bare `Enter`, but crush-gui 0.13 reports only non-printing keys to the
program, so those four do nothing yet and the arrows are the working shortcuts.

| fresh table | mid-hand (dealer hole card hidden) |
| --- | --- |
| ![fresh table](docs/ui-fresh.png) | ![mid-hand](docs/ui-mid-hand.png) |

| a win (dealer busts) | a bust |
| --- | --- |
| ![win](docs/ui-win.png) | ![bust](docs/ui-bust.png) |

The screenshots are rendered by noonoo from the markup the program produces
(`ui/screenshots.sh`); the alert icons are swapped for plain glyphs there
because the font has no emoji.

## Tests

```sh
./run-tests.sh
```

The last step builds `ui/headless`, a small Rust crate that starts the compiled
UI program in crush-gui's `HeadlessApp` (no window) and plays scripted clicks and
keys for fixed seeds: it checks the rendered cards, totals, which buttons are
enabled, the hidden hole card, illegal moves and the final bankroll. It needs a
Rust toolchain and `crushc` from crush-ast main 0.13; `ui/run-tests.sh` runs only
that step, and `SKIP_UI=1 ./run-tests.sh` leaves it out. crush-gui is taken from
crush-ast at the revision pinned in `ui/headless/Cargo.toml`
(`db081dd`, 0.13.0); set `CRUSH_AST_DIR` to build against a local checkout.

The script audits the engine's capabilities, runs the suite with
`crush-test` v0.1.1, plays one round of the app under the default step quota,
checks the parity table against Python, and runs `crush-pkg check` for the
library, the app and the test package. The suite covers hand values for every
rank pair, soft and hard aces, multiple aces, blackjack versus 21, the shoe and
its permutation, seeded determinism, every settlement path (including 3:2, both
naturals, doubles and pushes), illegal moves, the `view()` contract, and a
2,000-round self-play that must match the Python reference exactly.

## Not supported

- Splits, insurance, surrender, side bets.
- More than one player at the table.
- A cut card the player chooses (it is fixed at 20 cards).
- Anything outside integer dollars: `3:2` on an odd bet truncates toward the
  house, exactly as `bet * 3 / 2` says.

## Licence

MIT or Apache-2.0, at your option.
