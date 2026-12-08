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

[Game rules and flow specification](docs/GAME_RULES_SPEC.md) is the rulebook-backed target, reviewed against Ben Robbins's *Microscope*, First Edition (2011), and *Microscope Explorer*, with the latest [source audit](docs/SOURCE_AUDIT.md) on 2026-12-08. [Product direction](docs/PRODUCT_DIRECTION.md) links the target model and roadmap. The current application is a guided prototype, not a rules-complete implementation.

Scene lifecycles, owned Legacies, contribution snapshots, explicit corrections, and session pause/resume are implemented. The table still judges semantic consistency, character/category restrictions, semantic Push eligibility and special cases. The app records those reviews instead of turning an AI judgment into a rules authority. This remains a guided local prototype; AI execution and retrieval are future work.

## What is implemented

- A setup form for the history title, big picture, and 2–5 human or AI seats
- Game creation through FastAPI, with games and ordered players stored in SQLite
- Loading and error feedback during creation; the game screen uses the saved setup
- Guided setup: explicitly described bookends, structured Palette passes, one First Pass contribution per seat, and selectable first Lens
- Chronological insertion before a sibling, with Periods bounded by designated bookends
- A guided Lens-round turn rail based on the tabletop game loop
- A non-linear history board organized as History → Period → Event → Scene
- Dictated and played Scene lifecycles, fixed Push proposals, sealed ballots, and setup-order tie resolution
- Contribution snapshots, card versions, explicit corrections, flow undo boundaries, and session pause/resume
- To the Stars setup Oracle, Palette draft suggestions, and a searchable 27-card Godborn reference library
- A card inspector with parent/child summaries and direct navigation
- Persisted Period → Event → Scene cards with a Save/Discard editor for title, summary, details, tone, and notes

Game setup and history cards are persisted in SQLite; round flow and its action log are also persisted. Saved histories can be reopened from setup. The active game ID is kept in the `?game=` URL so refresh and copied links reload its saved setup. Period, Event, and Scene cards restore their hierarchy, sibling order, title, summary, details, tone, and notes. Focus, active seat, Lens, round, Palette, and Legacies restore on resume. The next architectural step is a durable event store plus an agent boundary that can retrieve the current Focus, Palette, ancestors, descendants, established facts, and relevant Legacies without giving the agent information or authority it should not have.

Saved histories can be permanently deleted from the resume list after confirming the history title. Deleting a history also removes its cards, player seats, game flow, and action log.

Card API routes:

- `GET /api/games/{game_id}/cards` loads a history’s cards.
- `POST /api/games/{game_id}/cards` inserts a child (`type`, `parentId`, optional `beforeId`, and content); Periods use `parentId: null`. Omit `beforeId` to append Events/Scenes or undesignated Periods. Once bookends are designated, new Periods require a sibling anchor after the starting bookend and at or before the ending bookend. The UI defaults to insertion before the ending bookend. Sibling positions shift atomically and reload in chronological order.
- `PUT /api/games/{game_id}/cards/{card_id}` replaces editable content using `expectedRevision`. A previously accepted card also requires a nonblank `correctionReason`. Completed Scene result/Tone changes use the explicit Scene correction command; generic editing may still correct titles/notes. Previous content versions and accepted snapshots remain intact.

The new `cards` table is created automatically on backend startup for existing databases. Existing saved games begin with an empty timeline. Previously unsaved browser-only cards cannot be recovered. Deleting a history also deletes its cards.

Run backend regression tests from `backend`:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Run the API acceptance collection from the repository root with the backend running on port 8000:

```powershell
postman collection run postman/collections/base_tests --env-var base_url=http://127.0.0.1:8000 --no-report-events
npm run build
```

The collection creates and deletes its own test history and covers setup, rounds, Legacy replacement/exploration, Scene completion, provenance, pause/resume, and reference APIs. Use a development database for acceptance runs. Latest verification (2026-12-08): 66 backend tests, 114 Postman requests / 128 assertions, production build, and browser checks of Oracle rolls, swapping, draft filling, and reference search all passed.

## Current prototype game flow

1. Agree on the Big Picture. Create starting/ending Periods with saved descriptions and Tone, and designate the earliest/latest Periods as bookends. Complete structured Palette passes (one Yes/No entry or decline per seat; repeat only if all add entries). Each original player then records one new Period or Event, in any order; no setup Scenes. Choose the first Lens and start rounds.
2. The Lens declares a Focus and adds one card or two nested cards.
3. Each other seat contributes one card in seat order. The Lens closing turn permits one card or two directly nested cards, just like the opening: Period + Event or Event + Scene. All contribution cards must be new to that turn.
4. The seat to the Lens’s right keeps their owned Legacy or designates a specific subject from the completed Focus, citing accepted contribution cards. A new designation replaces their previous Legacy. Other players may preserve the discarded Legacy by replacing their own, continuing the replacement chain if needed. Discarded subjects remain in the fiction and ownership history.
5. The same explorer independently selects any active Legacy, including another player’s or an earlier round’s. Contribute an Event or a completed dictated Scene. Exploration is independent of the previous Focus. The Lens then rotates; a planned session ending pauses here without finishing the history.

Create and save cards in the inspector, select the new contribution cards in the turn rail, and choose **Complete contribution**. Existing cards from earlier turns cannot be submitted as new contributions. AI seats are manually controlled in this slice.

**Undo last flow action** reverses the last main-flow choice or contribution acceptance and appends a withdrawal/undo entry. It preserves saved cards, Scene lifecycle/transcript/results, content versions/corrections, and session controls. A withdrawn contribution remains in the provenance record; accepting it again creates a fresh acceptance snapshot. Undo does not silently retcon fiction. Active Scenes must complete before main-flow undo; paused sessions must resume first. A finished history can still be reopened by undo.

- `GET /api/games/{game_id}/flow` loads state, revision, undo availability, and the latest 20 flow actions.
- `POST /api/games/{game_id}/flow/actions` accepts `set_bookends`, `palette_entry`, `palette_decline`, `first_pass`, `start`, `set_focus`, `advance`, `set_legacy`, `keep_legacy`, `preserve_legacy`, `finish_replacement`, `select_legacy`, `assign_legacy`, `finish`, or `undo`, plus `expectedRevision`. `set_bookends` takes ordered starting/ending `cardIds`; Palette actions take `seat` and entries take `paletteKind` (`yes`/`no`) and `text`; `first_pass` takes `seat` and one `cardIds` value; `start` takes the chosen first-Lens `seat`. Acceptance actions (`advance`, `first_pass`) also require `cardVersions`, mapping each submitted card ID to its reviewed content version; stale content returns 409. Scene commands use `action: "scene"` with a nested typed `scene` command. Session commands are `pause`, `resume`, and `plan_pause` (`stopAfterRound`).

The `game_flows` and `flow_actions` tables are created automatically. Existing histories begin at setup and keep their existing cards. Flow undo does not undo card edits. Existing active histories retain their turn state and free-text Palette. They can designate their earliest/latest Periods as bookends without restarting setup; bounds are enforced after designation. Existing histories still in setup must complete the new setup sequence; pre-existing drafts cannot count as new First Pass contributions. Setup state lives in the versioned flow JSON, so no schema migration or card-ID changes are required.

Per-seat AI execution, retrieval/fact indexing, moving previously saved cards, export/import, and sharing remain future work. Scene facts, character beliefs, and hearsay are recorded separately in the Scene transcript; no semantic consistency engine claims authority over the table.

## Owned Legacies and exploration

`legacyRecords` persist stable IDs, subjects, active/retired/unassigned status, owner seats, source card IDs and Focus round, and designation/replacement/preservation history. Each player owns at most one active Legacy. `legacies` remains a compatibility summary of active subjects. `designatedLegacyId` and `explorationLegacyId` are separate; the last completed exploration action also records its target ID.

- `set_legacy` takes `text` and nonempty unique `sourceCardIds` drawn from this Focus's accepted contributions. It designates a new subject for the current explorer; table review establishes that the cited fiction contains the subject. It cannot silently invent or approve a subject based on an AI judgment.
- `keep_legacy` retains the current explorer's existing active Legacy without requiring a new appearance in this Focus.
- When replacement discards an owned Legacy, `preserve_legacy` takes its pending `legacyId` and another player's `seat`. If that player already owns a Legacy, their discarded one becomes the next preservation choice. `finish_replacement` leaves the pending subject inactive and proceeds. Fiction and source appearances stay intact.
- `select_legacy` takes any active `legacyId` and begins exploration. Retired, unassigned, and unknown targets are rejected. The exploration target is independent of designation and ownership.

Older saved string-only Legacies become unassigned records with stable IDs, not guessed owners. The UI lets the table use `assign_legacy` (`legacyId`, `seat`) for a player with no active Legacy. Excess subjects stay unassigned and are not active Legacies. A saved legacy exploration pauses for explicit ownership assignment/target selection, retaining its saved contribution drafts. An older in-progress Focus reconstructs citation candidates from non-undone accepted actions. No database-table migration is required.

## Scene lifecycle

Select a new Scene in the inspector. The active creator records its mode, unanswered Question, setting, and established-fact review. Only one Scene is active at a time; main turns cannot advance or undo while it is unresolved.

- **Dictated:** the creator narrates events and answers the Question alone. Every original player records their Tone view after discussion. Finalize the Scene; matching initial views may be recorded directly; differing views require an explicit final table decision. Only a final ambiguous decision becomes the opposite Tone of its enclosing Event. No cast/thought/Push phases apply.
- **Played:** record up to two required and two banned characters/categories. Cast selection and opening thoughts proceed rightward from the creator, with the creator last. Required assignments must be filled; background minor characters (including thoughts/actions) and at most one specific Time force are supported. During play, typed transcript entries distinguish main-character actions, world/secondary narration, beliefs, and hearsay. A player cannot claim another seat's main-character authority through the command's target field; semantic/category judgments remain table reviews.
- **Closure:** a player proposes the explicit answer or a moot explanation. All original players confirm the result; a disagreement returns to play. Tone discussion/finalization then closes the Scene. Title/body text alone never counts as Scene completion. Legacy exploration permits completed dictated Scenes only.
- **Push:** immediately challenge eligible world/secondary narration or what happens to a main character, or propose eligible changes proactively (including unseen facts). Each player has one fixed proposal, including the original narrator. An unopposed proposal wins automatically. Otherwise each seat submits a sealed ballot supporting up to two proposals at strength 1–5; an empty ballot records equal support (the Rock). Highest totals win; ties resolve automatically by Scene setup order. Only the winning proposer enacts the result, by narrating or returning to play. Knowledge changes require disclosure and review through this process, without a separate player veto. Main-character choices/thoughts/reactions, setup, and dictated Scenes cannot be Pushed. Ordinary world narration also records character perception/knowledge and reaction.

`action: "scene"` carries `scene: {kind, cardId, seat, ...}`. Kinds are `begin`, `revise_setup`, `dictate`, `cast`, `thought`, `narrate`, `start_push`, `propose`, `open_vote`, `vote`, `consent_push`, `resolve_push`, `request_close`, `confirm_close`, `tone`, `complete`, and `correct`. Each command uses the shared expected flow revision. The Scene panel exposes the appropriate controls for its current phase. Before narration/play, the creator can revise setup with a recorded reason; cast/thought phases restart while their previous records remain in setup history. Cast validation prevents choices that would leave too few remaining seats to fulfill required roles. Completed results can be corrected explicitly with Question, setting, answer/moot explanation, final Tone, table review, and a correction reason; original accepted snapshots remain unchanged.

## Provenance and sessions

New `card_revisions` and `contributions` tables are created automatically at startup; no existing card columns change. Each new draft gets a content version with known creator/round/step (collaborative setup drafts may have no recorded creator). Every First Pass and round contribution records actor, session, round, phase, Focus or independent exploration Legacy, exact reviewed card versions, content, and completed Scene data. Acceptance undo marks that record withdrawn instead of deleting it. Edits to accepted fiction require explicit correction reasons, and version checks reject stale saves.

- `GET /api/games/{game_id}/contributions` returns accepted and withdrawn snapshots.
- `GET /api/games/{game_id}/cards/{card_id}/versions` returns immutable saved content versions and correction reasons.
- `pause` freezes new cards, card edits, Scene actions, and main-flow actions while keeping reads available. `resume` restores the exact state with the same roster and advances the session number.
- `plan_pause` marks this Focus as the session's last; play pauses automatically after its Legacy exploration. It can be cancelled. Manual pause is also available mid-turn/Scene.

Session state lives in the versioned flow JSON; it is separate from history status. Flow undo never rewinds session controls or Scene fiction. Historical games without new provenance retain their cards/actions; known old accepted cards still require correction reasons. Imported baselines are explicitly marked with unknown original authors, and the app does not fabricate historical accepted snapshots. Old generic Scenes stay readable but must acquire a completed lifecycle when eligible as a new turn contribution. This shared local prototype has manually operated seats; sealed ballot display is not an authentication system for remote players.

## Source review and quick references

See [the source audit](docs/SOURCE_AUDIT.md) for verified rules, source page references, corrections, and remaining table judgments. Setup includes the six-die **To the Stars** Oracle and clearly labeled app-authored Palette examples. Suggestions fill drafts and require normal table acceptance.

The searchable **Magical Girl / Godborn** library contains 27 source cards (7 Periods, 14 Events, 6 Scenes), authors, hierarchy, original text, Palette, and import notes. It is stored independently from active histories. Three uncertain Tone labels and a missing Subterfuge card are explicitly flagged. Versioned seeds live in `backend/app/seeds`; changing stored source versions requires a new version ID. Catalogue/detail APIs are under `/api/setup/oracles` and `/api/reference/decks`; Oracle `POST /{id}/roll` accepts optional six `dice` and `swap`.
