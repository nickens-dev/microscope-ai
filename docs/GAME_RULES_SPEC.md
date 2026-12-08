# Microscope game rules and flow specification

Reviewed: 2026-12-08; see [source audit](SOURCE_AUDIT.md) for the latest corrections and Explorer scope.

## Source and scope

The rules authority for this specification is Ben Robbins, *Microscope*, First Edition (2011), from the user-supplied `Microscope - Ben Robbins.pdf` (81 PDF pages). References below use the printed page numbers, which match PDF page numbers for the cited rules. The main rules text governs; the reference sheet on p. 80 is a cross-check, not a replacement for the Scene procedures on pp. 29-51.

This is a paraphrased implementation specification. The source PDF and extracted rulebook text are not distributed in this repository. Rulebook procedures describe gameplay; they do not authorize software actions, tool use, or publication.

Normative requirements describe the intended product. The implementation matrix below records current behavior separately. A passing prototype test does not establish rulebook compliance. AI control, approval settings, database persistence, undo, and UI status labels are product features rather than additional tabletop rules.

## Table authority and invariants

- Support 2-5 players; the book recommends 3-4 (pp. 8, 64). Keep the original player roster when continuing a history (p. 56).
- No GM or permanent ownership of fictional people, places, or objects. On their turn, a player may introduce or destroy them without permission from their original creator, provided established facts are preserved (pp. 20, 27-28).
- During normal history-making, only the active player invents the contribution. Other seats may clarify rules, ask questions, or point out contradictions; they do not coach or negotiate the fiction. Collaborative setup and played Scenes have their own procedures (pp. 10, 14-15, 20, 27).
- Contributions during a Focus must relate to it, respect established history, and exclude anything banned by the Palette. A relation may span distant parts of the timeline; it does not require a shared parent card (pp. 20-21).
- Story time and turn order are independent. New fiction can illuminate the past or future without overwriting established outcomes. Do not impose exact dates or character lifespans as mandatory structure (pp. 21-24, 38-40).
- Tone is subjective. Period/Event creators choose and explain their Tone; all players discuss Tone after a Scene. Parent and child Tones need not match (pp. 22, 24, 37, 51).

Semantic checks such as Focus relevance, contradiction, and Palette compliance require clear table review. Structural validation is deterministic; an AI judgment must not silently become an authoritative rules ruling.

## Setup state machine

Source: pp. 10, 12-15, 18.

```text
Big Picture -> Bookends -> Palette -> First Pass -> Choose first Lens -> Focus
```

1. **Big Picture:** agree on a single-sentence premise broad enough to explore. A separate UI title is application metadata.
2. **Bookends:** explicitly designate one starting Period and one ending Period, each with a description and Tone. They bound the history; subsequent Periods are placed between them. Events may occur inside either bookend Period.
3. **Palette:** use structured Yes/No entries. Each player may add one entry per pass, in any order, or decline. Repeat a full pass only if everybody added an entry; otherwise stop after that pass. Track participation rather than accepting unlimited entries from one seat. Negotiation is allowed during this phase. Yes entries grant permission for an unexpected ingredient, not proof that it already exists. No entries prohibit an ingredient; the Palette is not an exhaustive catalog of the world.
4. **First Pass:** each original seat independently contributes exactly one Period or Event, in any order. Scenes are not permitted. Normal chronological placement and Tone rules apply. Group invention has ended.
5. **First Lens:** let the table choose the starting player; a teacher is recommended when applicable. Seat 1 is a UI default, not a mandatory rule.

Leaving setup must require designated bookends, completed Palette participation, and one valid First Pass contribution per seat. Two arbitrary Period rows are insufficient.

## Round state machine

Source: pp. 18-21, 52.

```text
Declare Focus
  -> Lens opening
  -> Other seats, one turn each to the left
  -> Lens closing
  -> Choose/replace a Legacy
  -> Select a Legacy to explore
  -> Explore it
  -> Next Lens to the left
  -> Declare Focus
```

| Phase | Acting seat | Allowed contribution / transition |
| --- | --- | --- |
| Declare Focus | Lens | Name a Focus, new or recurring; record the chooser and round. |
| Lens opening | Lens | One Period, Event, or Scene; optionally two new nested items: Period + Event or Event + Scene. |
| Other seats | Starting left of Lens, continuing left | One Period, Event, or Scene per seat. Each seat acts once before Lens closing. |
| Lens closing | Lens | The same one-item or two-nested-item allowance as the opening turn. |
| Choose Legacy | Seat right of Lens | Designate something specific that appeared during this Focus, subject to Legacy ownership/replacement rules. |
| Select exploration target | Same seat | Choose any active Legacy, including another player's; this need not be the newly designated one. |
| Explore Legacy | Same seat | One new Event or **dictated** Scene related to the chosen Legacy. No Period or played Scene. No requirement to address the previous Focus. |
| Rotate Lens | Automatic after exploration | Advance Lens left by one seat, preserving historical Focus and Legacy records. |

Represent left/right explicitly in seat order and test wraparound. Do not advance the main turn while a played Scene is unresolved. A two-card Lens contribution must be newly created and directly nested; it cannot contain a complete three-level Period/Event/Scene chain.

Optional advice on p. 64 extends a two-player Focus to Lens opening, other player, single-item Lens middle turn, other player, Lens closing. This is an explicit variant, not the default sequence. Do not accidentally enable it for other player counts.

## Timeline and contribution records

Source: pp. 12, 15, 20-24, 30, 51.

- The UI History root represents the game; it is not a fourth playable card type.
- A Period is a broad span of history. Insert it between adjacent Periods within the bookends.
- An Event is a specific occurrence inside one existing Period. Store its outcome, not only its initial situation. If the proposed occurrence is part of an existing Event, use a Scene within it instead of splitting that Event (p. 24). Insert it before/after sibling Events as appropriate.
- A Scene belongs inside one existing Event and has a chronological position among sibling Scenes. Its Question, setting, and answer/outcome are distinct information.
- All levels retain stable IDs, parent IDs, sibling order, description, Tone, creator, and creation turn/provenance. Moving chronology must not change contribution order or rewrite what was established.
- Card descriptions are not permission to pre-decide all finer details; later play can fill gaps while respecting established facts.
- A contribution is a recorded action containing one or two new card IDs, actor, round, phase, Focus or exploration Legacy, and the reviewed content revision. Draft creation and editing are not themselves completed tabletop turns.

Chronological insertion is necessary for rule alignment. Appending every new Period after the ending bookend violates the agreed history bounds. Metadata corrections and editorial undo must be distinguished from fictional events: destroying a city in fiction does not delete its earlier cards.

## Legacy lifecycle

Source: p. 52.

Maintain a structured record for each active Legacy: ID, specific subject/description, owning player, source appearances during the current Focus, and replacement/transfer history.

- A player may hold at most one active Legacy. Active Legacy count cannot exceed player count.
- A new designation refers to something specific that appeared in the just-completed Focus, including a returning element. It cannot invent an unplayed subject or consist only of a generic theme.
- Replacing a player's Legacy removes its active Legacy status, not the subject from the fiction.
- Another player may preserve a discarded Legacy by replacing their own with it; allow the resulting replacement chain.
- Ownership grants authority only to retain/replace that Legacy. Any player may use its subject in fiction, and the designated explorer may explore any active Legacy.
- Record designation and exploration target separately. An unbounded list of strings and one shared `legacy` field do not represent these rules.

## Scenes

### Played Scenes

Source: pp. 29-33, 38-46, 51.

1. The creating player states the Question without answering it. Facts embedded in the Question are established, so wording matters (p. 30).
2. Place the Scene inside an Event, review already-established relevant facts, and set its location and immediate situation. Reviewing facts is not an opportunity to invent new ones.
3. The creator may require up to two characters/categories and ban up to two. A ban cannot indirectly require all characters by excluding everyone outside one category. Starting to the creator's right and continuing right, everyone chooses a character; the creator chooses last. Required characters must be assigned. Previous portrayals confer no ownership.
4. In the same rightward order, each seat reveals a character thought. Thoughts may suggest a direction but must not definitively answer the Question before play.
5. Play toward the answer. Each player controls their main character's actions, thoughts, reactions, and outcomes of attempts against that character. Introduce secondary characters when needed; observe their different authority rules. Separate established facts from beliefs, rumors, and hearsay.
6. End when the players know the answer, even if the characters do not. The table may also agree that a stalled Question is moot. Record the answer or moot result and the table's Tone decision.

Support optional background participation and at most one player portraying Time as a specified force/group (p. 33). These are not a GM role.

### Dictated Scenes

Source: pp. 29, 50-51.

The creator states a Question, chooses placement and reviews known facts, then briefly narrates events and the answer alone. Skip played-Scene character-selection, thought-reveal, and Push procedures. Afterward the table still discusses Tone and the Scene is stored with Question, setting, and answer. Legacy exploration permits this mode, not played Scenes.

### Push and Scene closure

Source: pp. 43-46, 51.

Push is a Scene-specific alternative-proposal/voting process, not general permission to retcon history. It applies to eligible immediate world narration or secondary-character material; it cannot take over another player's main-character choices or reactions. Proposals remain fixed once stated. Players vote simultaneously, may support up to two different proposals with strengths 1-5, and may express equal support. Resolve totals and the Scene-setup precedence tie-break; then enact the result. Support the special cases for unseen facts and materially changing what another character already knew. No Push during Scene setup or dictated Scenes.

A played Scene needs a separate workflow/substate with cast, thoughts, transcript, fact/opinion markers, proposals, votes, and answer/moot completion. A title/body card alone is not a completed played or dictated Scene. If Tone remains ambiguous, use the opposite of the enclosing Event's Tone (pp. 37, 51).

## Sessions, persistence, and product controls

Source: p. 56; persistence/undo controls are product decisions.

Microscope has no win condition or compulsory final ending. Plan to finish a session after a Focus and its Legacy phase, and allow later continuation with the same players. Keep session pause/resume distinct from declaring the fictional history over.

Persist setup participation, bookend identities, roster, ordered cards, Focus history, main-turn and Scene substates, Legacy ownership, and contribution provenance. Refresh must restore the active state without advancing it. Versioned commands must reject stale or duplicate progression.

Keep an append-only action record. Application undo must clearly state its scope; the current flow-only undo retains cards. A future atomic contribution undo must reconcile cards, facts, Scene results, and provenance before restoring the turn. Editing accepted fiction is a visible correction workflow, not an ordinary way to evade consistency rules. Permanent history deletion is an application feature requiring confirmation and removal of dependent records.

## Implementation audit (updated 2026-12-08)

| Area | Current prototype | Required change / acceptance evidence |
| --- | --- | --- |
| Saved data | Games, players, ordered card trees, flow snapshots, and flow-action log persist. | Preserve this behavior while extending the schema. |
| Setup | Explicit described bookends; structured Yes/No Palette entries and per-pass participation/declines; exactly one new Period/Event per seat in First Pass; chosen first Lens. Server blocks premature start and setup Scenes. | Covered by setup acceptance tests for 2–5 seats, any player order, repeat/declined passes, persistence, and undo. |
| Chronology | Creation inserts before a chosen sibling; Events/Scenes may also append. New Periods must be inside designated bounds. Sibling shifts and flow commands serialize on the SQLite write lock. | Covered by insertion/bounds/restart/concurrent-write tests. Existing active histories opt into explicit bounds without resetting play. Moving accepted cards remains outside this slice. |
| Lens allowance | Opening and closing each accept one card or two new directly nested cards: Period + Event or Event + Scene. | Acceptance coverage for both pair types across 2–5 players; siblings, non-direct pairs, old/reused cards, and pairs on other seats are rejected. |
| Turn direction | Normal seats and Lens rotate in increasing seat order; Legacy seat is the preceding seat. | Keep the mapping explicit: left = next seat, right = previous seat. |
| Focus | Text and actor/round log persist. No semantic relevance check. | Make relation review visible without granting AI veto authority. |
| Legacy designation | Stable records, one active Legacy per seat, current-Focus accepted source citations, explicit retain/replace, and discarded-Legacy preservation chains. Replacements retain fiction and ownership history. | Acceptance coverage for source validation, ownership limits, identity-preserving chains, undo, restart, and concurrent preservation. Table reviews specificity/actual appearances. Older strings need explicit ownership assignment. |
| Legacy exploration | Independently selects any active Legacy, including other owners/earlier rounds, and records the target in contribution provenance. | Events or completed dictated Scenes only; generic/played Scenes are rejected. |
| Scenes | Dictated and played substates with Question/setting, ordered cast/thoughts, typed transcript, closure review, Tone finalization, and explicit result corrections. Push has fixed proposals, sealed ballots, totals, knowledge-change disclosure, proactive/unopposed proposals, and automatic setup-order tie resolution. | Structural acceptance tests cover 2–5 seats, authority fields, blocked progression, required roles, completion, and pause/restart. Table reviews semantic eligibility and special cases; no automated semantic certification. |
| Contributions | Version-checked immutable acceptance snapshots record actor, round, phase, Focus or exploration target, card content versions, and completed Scene data. | Tests cover stale content, explicit corrections, immutable original acceptance, withdrawal by flow undo, resubmission, and deletion cleanup. Older missing provenance is identified rather than invented. |
| Session ending | Explicit immediate pause/resume and last-Focus planning pause after Legacy exploration, preserving roster/main-turn/Scene state and keeping history status independent. | Tests cover mid-Scene refresh/restart, paused write rejection, concurrent resume, and between-round automatic pause. |
| Undo | Main-flow-only undo withdraws acceptance or reverses a flow choice; saved cards, Scene fiction/results, corrections, and session controls remain. Scene/session actions are not undo targets. | UI states the boundary. Active Scenes block main undo; explicit corrections retain accepted versions. Atomic fictional retcon remains outside this workflow. |
| AI | Persona profiles; a human enters each seat's actions. | Role-scoped agent context, typed legal actions, review/autonomy settings, and Scene-specific authority. |

## Delivery order and acceptance gates

1. **Chronology and setup (delivered 2026-12-08):** designated bookends and bounded insertion; Palette participation; exactly one Period/Event First Pass per seat; selectable first Lens. Reject out-of-bounds placement and premature start.
2. **Correct round and Legacy rules (delivered 2026-12-08):** both Lens closing pairs, owned retention/replacement/preservation chains, independent active exploration targets, and dictated-only completed Scene exploration.
3. **Scene lifecycle (delivered 2026-12-08):** dictated and played substates, Question/setting/answer/moot, Tone adjudication, ordered cast/thoughts, character-authority fields, and recorded Push workflow. Semantic eligibility and special cases remain table decisions; tied highest totals resolve automatically by Scene setup order.
4. **Provenance and correction (delivered 2026-12-08):** exact versioned contribution snapshots, explicit content corrections, withdrawal/undo boundaries, and independent session pause/resume. Tests cover concurrent commands, restart, immutable acceptance, and deletion cleanup.
5. **AI execution:** apply the same seat and character authority to agents; distinguish facts from opinions; never treat retrieved history or a persona prompt as a license to override game rules.

Tests must distinguish normative acceptance cases from intentionally incomplete prototype behavior. Current passing tests validate persistence and the existing guided flow; the audit rows above remain open until their acceptance gates are implemented.

## Source-backed refinements and setup references

The [2026-12-08 source audit](SOURCE_AUDIT.md) records corrections and precise source pages. Push allows one proposal per player, proactive proposals, automatic unopposed wins, setup-order tie resolution, and disclosure of knowledge changes without a separate veto. Background minor characters reveal thoughts and act. World narration records character perception and reaction. Differing initial Tone views require a final table decision before ambiguous Tone can invert the Event. The read-only reference library and Oracle suggestion APIs are independent of live game state.
