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

Important open corrections: chronological insertion/bookend bounds, structured Palette and First Pass setup, two nested cards on the Lens closing turn, owned/replaced Legacies with a separate exploration choice, and played/dictated Scene lifecycles. The audit in the specification explains these differences. Current tests cover prototype behavior; they do not certify complete rules compliance.

## What is implemented

- A setup form for the history title, big picture, and 2–5 human or AI seats
- Game creation through FastAPI, with games and ordered players stored in SQLite
- Loading and error feedback during creation; the game screen uses the saved setup
- A guided Lens-round turn rail based on the tabletop game loop
- A non-linear history board organized as History → Period → Event → Scene
- A card inspector with parent/child summaries and direct navigation
- Persisted Period → Event → Scene cards with a Save/Discard editor for title, summary, details, tone, and notes

Game setup and history cards are persisted in SQLite; round flow and its action log are also persisted. Saved histories can be reopened from setup. The active game ID is kept in the `?game=` URL so refresh and copied links reload its saved setup. Period, Event, and Scene cards restore their hierarchy, sibling order, title, summary, details, tone, and notes. Focus, active seat, Lens, round, Palette, and Legacies restore on resume. The next architectural step is a durable event store plus an agent boundary that can retrieve the current Focus, Palette, ancestors, descendants, established facts, and relevant Legacies without giving the agent information or authority it should not have.

Saved histories can be permanently deleted from the resume list after confirming the history title. Deleting a history also removes its cards, player seats, game flow, and action log.

Card API routes:

- `GET /api/games/{game_id}/cards` loads a history’s cards.
- `POST /api/games/{game_id}/cards` appends a child (`type`, `parentId`, and content); Periods use `parentId: null`.
- `PUT /api/games/{game_id}/cards/{card_id}` replaces editable content (`title`, `summary`, `body`, `notes`, `tone`). Type and parent remain fixed.

The new `cards` table is created automatically on backend startup for existing databases. Existing saved games begin with an empty timeline. Previously unsaved browser-only cards cannot be recovered. Deleting a history also deletes its cards.

Run backend regression tests from `backend`:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The Postman collection also exercises card creation, nesting, editing, reload, validation, and history deletion. It creates and deletes its own test history.

## Current prototype game flow

1. During prototype setup, add at least two Periods and optional initial cards/Palette notes, then choose **Start rounds**. This does not yet validate bookend identity/bounds, Palette passes, or each seat’s First Pass; the target First Pass allows Periods/Events only.
2. The Lens declares a Focus and adds one card or two nested cards.
3. Each other seat contributes one card in seat order; the current prototype then accepts one final Lens card. The rulebook also permits two nested cards on this closing turn; that correction is pending.
4. The seat to the Lens’s right enters a Legacy and explores it with an Event or generic Scene. This is a prototype shortcut: the target requires Legacy ownership/replacement, a separate choice of any active Legacy, and Event or dictated Scene exploration.
5. The Lens rotates to the next seat for the next round. Finish a history between rounds.

Create and save cards in the inspector, select the new contribution cards in the turn rail, and choose **Complete contribution**. Existing cards from earlier turns cannot be submitted as new contributions. AI seats are manually controlled in this slice.

**Undo last flow action** restores the previous turn state and appends an undo entry to the log. It leaves saved cards intact so they can be revised or resubmitted after undo. Undo can also reopen a completed history. Flow commands carry an expected revision; stale commands return 409 and the UI reloads the latest state.

- `GET /api/games/{game_id}/flow` loads state, revision, undo availability, and the latest 20 flow actions.
- `POST /api/games/{game_id}/flow/actions` accepts `start`, `set_focus`, `advance`, `set_legacy`, `finish`, or `undo`, plus `expectedRevision` and any required `text` or `cardIds`.

The `game_flows` and `flow_actions` tables are created automatically. Existing histories begin at setup and keep their existing cards. Flow undo does not undo card edits. Full Scene role-play, per-seat AI execution, chronological reordering, and a rules-complete setup wizard remain future work.
