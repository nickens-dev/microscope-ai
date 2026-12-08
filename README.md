# Microscope AI

A local-first React prototype for running *Microscope* games with a mixed table of human and AI players.

## Run it

Start the backend in one PowerShell terminal:

```powershell
cd C:\Projects\microscope-ai\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If the virtual environment is missing, create it with `python -m venv .venv` and install dependencies with `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.

Start the frontend in another terminal:

```powershell
cd C:\Projects\microscope-ai
npm ci
npm run dev
```

Open the URL Vite prints. The development server proxies `/api` to the backend on port 8000.

## Rules target and current limitations

[Game rules and flow specification](docs/GAME_RULES_SPEC.md) is the rulebook-backed target, reviewed on 2026-12-01 against Ben Robbins's *Microscope*, First Edition (2011). [Product direction](docs/PRODUCT_DIRECTION.md) links the target model and roadmap. The current application is a guided prototype, not a rules-complete implementation.

Important open corrections: dictated/played Scene lifecycles and dictated-only Legacy Scene exploration. Chronology, guided setup, both Lens-turn allowances, owned Legacy replacement/preservation, and independent exploration selection are implemented. Tests cover these structural rules; they do not certify full rules compliance.

## What is implemented

- A setup form for the history title, big picture, and 2–5 human or AI seats
- Game creation through FastAPI, with games and ordered players stored in SQLite
- Loading and error feedback during creation; the game screen uses the saved setup
- Guided setup: explicitly described bookends, structured Palette passes, one First Pass contribution per seat, and selectable first Lens
- Chronological insertion before a sibling, with Periods bounded by designated bookends
- A guided Lens-round turn rail based on the tabletop game loop
- A non-linear history board organized as History → Period → Event → Scene
- A card inspector with parent/child summaries and direct navigation
- Persisted Period → Event → Scene cards with a Save/Discard editor for title, summary, details, tone, and notes

Game setup and history cards are persisted in SQLite; round flow and its action log are also persisted. Saved histories can be reopened from setup. The active game ID is kept in the `?game=` URL so refresh and copied links reload its saved setup. Period, Event, and Scene cards restore their hierarchy, sibling order, title, summary, details, tone, and notes. Focus, active seat, Lens, round, Palette, and Legacies restore on resume. The next architectural step is a durable event store plus an agent boundary that can retrieve the current Focus, Palette, ancestors, descendants, established facts, and relevant Legacies without giving the agent information or authority it should not have.

Saved histories can be permanently deleted from the resume list after confirming the history title. Deleting a history also removes its cards, player seats, game flow, and action log.

Card API routes:

- `GET /api/games/{game_id}/cards` loads a history’s cards.
- `POST /api/games/{game_id}/cards` inserts a child (`type`, `parentId`, optional `beforeId`, and content); Periods use `parentId: null`. Omit `beforeId` to append Events/Scenes or undesignated Periods. Once bookends are designated, new Periods require a sibling anchor after the starting bookend and at or before the ending bookend. The UI defaults to insertion before the ending bookend. Sibling positions shift atomically and reload in chronological order.
- `PUT /api/games/{game_id}/cards/{card_id}` replaces editable content (`title`, `summary`, `body`, `notes`, `tone`). Type and parent remain fixed.

The new `cards` table is created automatically on backend startup for existing databases. Existing saved games begin with an empty timeline. Previously unsaved browser-only cards cannot be recovered. Deleting a history also deletes its cards.

Run backend regression tests from `backend`:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The Postman collection also exercises card creation, nesting, editing, reload, validation, and history deletion. It creates and deletes its own test history.

## Current prototype game flow

1. Agree on the Big Picture. Create starting/ending Periods with saved descriptions and Tone, and designate the earliest/latest Periods as bookends. Complete structured Palette passes (one Yes/No entry or decline per seat; repeat only if all add entries). Each original player then records one new Period or Event, in any order; no setup Scenes. Choose the first Lens and start rounds.
2. The Lens declares a Focus and adds one card or two nested cards.
3. Each other seat contributes one card in seat order. The Lens closing turn permits one card or two directly nested cards, just like the opening: Period + Event or Event + Scene. All contribution cards must be new to that turn.
4. The seat to the Lens’s right keeps their owned Legacy or designates a specific subject from the completed Focus, citing accepted contribution cards. A new designation replaces their previous Legacy. Other players may preserve the discarded Legacy by replacing their own, continuing the replacement chain if needed. Discarded subjects remain in the fiction and ownership history.
5. The same explorer independently selects any active Legacy, including another player’s or an earlier round’s. Add an Event or generic Scene exploring that target; exploration need not follow the previous Focus. The Lens then rotates to the next seat. Dictated-only Scene enforcement awaits the Scene-lifecycle slice.

Create and save cards in the inspector, select the new contribution cards in the turn rail, and choose **Complete contribution**. Existing cards from earlier turns cannot be submitted as new contributions. AI seats are manually controlled in this slice.

**Undo last flow action** restores the previous turn state and appends an undo entry to the log. It leaves saved cards intact so they can be revised or resubmitted after undo. Undo can also reopen a completed history. Flow commands carry an expected revision; stale commands return 409 and the UI reloads the latest state.

- `GET /api/games/{game_id}/flow` loads state, revision, undo availability, and the latest 20 flow actions.
- `POST /api/games/{game_id}/flow/actions` accepts `set_bookends`, `palette_entry`, `palette_decline`, `first_pass`, `start`, `set_focus`, `advance`, `set_legacy`, `keep_legacy`, `preserve_legacy`, `finish_replacement`, `select_legacy`, `assign_legacy`, `finish`, or `undo`, plus `expectedRevision`. `set_bookends` takes ordered starting/ending `cardIds`; Palette actions take `seat` and entries take `paletteKind` (`yes`/`no`) and `text`; `first_pass` takes `seat` and one `cardIds` value; `start` takes the chosen first-Lens `seat`.

The `game_flows` and `flow_actions` tables are created automatically. Existing histories begin at setup and keep their existing cards. Flow undo does not undo card edits. Existing active histories retain their turn state and free-text Palette. They can designate their earliest/latest Periods as bookends without restarting setup; bounds are enforced after designation. Existing histories still in setup must complete the new setup sequence; pre-existing drafts cannot count as new First Pass contributions. Setup state lives in the versioned flow JSON, so no schema migration or card-ID changes are required.

Full Scene role-play, per-seat AI execution, and moving previously saved cards remain future work. Chronological placement is selected when creating a card; this slice does not move established fiction.

## Owned Legacies and exploration

`legacyRecords` persist stable IDs, subjects, active/retired/unassigned status, owner seats, source card IDs and Focus round, and designation/replacement/preservation history. Each player owns at most one active Legacy. `legacies` remains a compatibility summary of active subjects. `designatedLegacyId` and `explorationLegacyId` are separate; the last completed exploration action also records its target ID.

- `set_legacy` takes `text` and nonempty unique `sourceCardIds` drawn from this Focus's accepted contributions. It designates a new subject for the current explorer; table review establishes that the cited fiction contains the subject. It cannot silently invent or approve a subject based on an AI judgment.
- `keep_legacy` retains the current explorer's existing active Legacy without requiring a new appearance in this Focus.
- When replacement discards an owned Legacy, `preserve_legacy` takes its pending `legacyId` and another player's `seat`. If that player already owns a Legacy, their discarded one becomes the next preservation choice. `finish_replacement` leaves the pending subject inactive and proceeds. Fiction and source appearances stay intact.
- `select_legacy` takes any active `legacyId` and begins exploration. Retired, unassigned, and unknown targets are rejected. The exploration target is independent of designation and ownership.

Older saved string-only Legacies become unassigned records with stable IDs, not guessed owners. The UI lets the table use `assign_legacy` (`legacyId`, `seat`) for a player with no active Legacy. Excess subjects stay unassigned and are not active Legacies. A saved legacy exploration pauses for explicit ownership assignment/target selection, retaining its saved contribution drafts. An older in-progress Focus reconstructs citation candidates from non-undone accepted actions. No database-table migration is required.
