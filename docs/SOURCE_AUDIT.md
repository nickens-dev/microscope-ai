# Source review — 2026-12-08

Reviewed against the supplied *Microscope* and *Microscope Explorer* PDFs by Ben Robbins, and the supplied Magical Girl / Godborn document. Page numbers below are printed book pages. This is a structural rules review, not certification of every possible fictional situation.

## Verified flow

- Setup: Big Picture, described starting/ending Periods, structured Palette passes, one Period/Event per original player, then first Lens (Microscope pp. 12–15).
- Rounds: Focus; Lens opening; other players in seat order; Lens closing; Legacy designation/replacement and independent exploration selection (pp. 18–21, 50–52). Lens opening and closing allow two directly nested cards. An explorer may choose any existing Legacy, independently of the Legacy just designated.
- Dictated Scenes: Question and placement/setting first, then the creator narrates and answers; no cast, thoughts, or Push. Played Scenes: Question/setting/restrictions, cast rightward with creator last, thoughts, play, answer or agreed moot result, then Tone (pp. 29–40, 50–51).
- An unfinished Scene blocks accepting its contribution. Draft card creation and accepted contribution snapshots are separate. Session pause/resume preserves the active Scene and turn. Main-flow undo withdraws an acceptance without erasing its fiction, source versions, or completed Scene.

## Corrections made from this review

- Push permits one fixed proposal per player, including the original narrator. Tied highest totals resolve automatically in Scene setup order. Only the winning proposer enacts the result, either by narrating or returning to play (pp. 43–44).
- Proactive Push supports unseen facts and other eligible changes without requiring a preceding transcript entry. An unopposed proposal wins without voting. Changes to established character knowledge must be disclosed and resolved through Push, without a separate affected-player veto (pp. 45–46).
- What happens to a main character may be Pushed; their decisions, thoughts, and reactions remain their player's authority. Background participants still portray minor characters, reveal thoughts, and act. Time must be a specific force/group rather than generic Time (pp. 33, 37–43).
- Ordinary world narration records how a character perceives/knows the fact and reacts; unseen facts use Push (pp. 39–40).
- Different initial Tone views require a recorded final table decision. They do not automatically mean ambiguous Tone. Only a final ambiguous decision takes the opposite Tone of the enclosing Event (p. 51).

Per-seat Tone views, closure confirmations, review checkboxes, and typed authority fields are application recording protocols. The table still decides fictional consistency, eligible character categories, whether an answer truly resolves the Question, and semantic Push eligibility. The app does not delegate these judgments to AI. Explorer variants such as Union, Chronicle, and Echo are outside this implementation.

## Quick setup aid

`to-the-stars-v1` implements one complete starting Oracle from Explorer pp. 50–55: six trends, six impacts, and the 48-element grid on p. 54. Six d6 select trend, A column/row, impact, B column/row. A uses physical columns 1–6 and B uses overlapping columns 3–8. Swapping the two elements reuses the same dice. The result is a discussion prompt that fills the Big Picture only when selected.

The six Yes and six No Palette suggestions are explicitly app-authored discussion examples inspired by Explorer pp. 14–17 and 50–55, not a published random Palette table. Choosing one fills a draft; the ordinary per-seat Palette process still accepts or declines it. Rolling and browsing never advance a game.

## Magical Girl / Godborn reference import

[Original document](https://drive.google.com/file/d/1eYqwgoJQtbVXE7JXQGDEvHF6BVFbhPsX), source modified 2026-05-09. The supplied document is an existing history: 7 Periods, 14 Events, and 6 Scenes. Its 27 cards, hierarchy, authors (including joint signatures), source order, bookends, Big Picture, Palette, and recorded table notes are preserved in a separate read-only library. Source text, line ranges, raw card blocks, and a SHA-256 digest retain provenance.

Three Tone labels are preserved without canonical inference: The Resistance and its Black Rose Scene say LIGHT/DARK; Backlash says BLACK HOLE OF DARK. The play order names Subterfuge without a matching card body; no card was invented. Scene mode, formal answer, cast, and completion are not inferred from prose. The source's recorded turn is not resumed and its cards do not become facts in another game.

## Storage and expansion

Versioned JSON seeds live in `backend/app/seeds`. Startup inserts missing versions into independent `reference_resources` and `reference_cards` tables. Repeated seeding does not duplicate records; changing an already stored version's fingerprint is rejected. Add a new version ID for source updates, keeping existing references intact. Game deletion does not delete the library.

API: `GET /api/setup/oracles`, `GET /api/setup/oracles/{id}`, `POST /api/setup/oracles/{id}/roll` (optional six integer `dice` and `swap`); `GET /api/reference/decks`, `GET /api/reference/decks/{id}` (optional literal `q` and `kind` filters). These endpoints do not mutate games, cards, flow actions, or contribution records.

Acceptance coverage includes source counts/hierarchy/hash, uncertain data, deterministic overlapping-grid rolls and swapping, input validation, seed idempotence, game/library isolation, fixed Push proposals and setup-order ties, proactive unopposed Push, minor-character participation, perception requirements, and final Tone decisions.

## Verification record — 2026-12-08

- Backend: 66 tests passed, including source-rule regressions and reference/game isolation.
- API: 114 Postman requests and 128 assertions passed against the staged local backend.
- UI: production build passed; browser checks confirmed deterministic Oracle rolls, element swapping, explicit Big Picture draft filling, and reference search/card display.
- Local database rollout: a SQLite backup preceded seeding. The two resource versions and 27 cards were inserted; a second seed pass created no duplicates. All pre-existing game, player, card, flow, and action rows were unchanged.

The SQLite database and verification backup are local runtime artifacts and are not committed. A fresh checkout creates the library tables and seeds the same versioned references when the backend starts. Existing running backend processes need restarting to load the new routes and seed logic.
