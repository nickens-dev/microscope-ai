# Product direction

## Product principle

The app facilitates Microscope: it owns navigation, persistence, turn/Scene state, legal structural choices, and context assembly. Humans and agents create the history with the authority granted to their current seat and Scene role.

The normative target is [Game rules and flow specification](GAME_RULES_SPEC.md), reviewed against Ben Robbins's First Edition (2011) rulebook on 2026-12-01. Its implementation audit distinguishes intended rules from the current guided prototype. Resolve rules questions from the cited main-text pages, rather than treating prototype behavior as the specification.

## Target game model

```text
Game
|-- original players: ordered human/agent seats
|-- setup: Big Picture, explicit bookends, Palette passes, First Pass, first Lens
|-- ordered timeline: Period -> Event -> Scene
|-- rounds: Focus, Lens, ordered contributions, closing turn
|-- Legacies: subject, owner, source appearances, replacement/transfer, exploration target
|-- Scene state: mode, Question, setting, cast, thoughts, play, Push, answer/moot, Tone
|-- sessions: pause/resume and last-Focus intent
|-- facts: established statements, separated from character beliefs/hearsay
`-- action log and accepted-content provenance
```

Each card needs identity, parent, chronological sibling position, description, Tone, creator, and creation turn. A Scene additionally needs played/dictated mode, Question, setting, and answer/outcome. Played Scenes add required/banned characters, cast, thoughts, transcript, and conflict resolution. Contribution records are separate from draft card creation.

The database persists games/players, versioned card content, Scene and session substates, flow actions, and exact accepted contribution snapshots with correction/withdrawal history. Dedicated fact indexing, retrieval, and agent execution remain future work.

## Agent boundary

Supply role-specific context rather than the entire database:

1. Big Picture, bookends, and Palette, distinguishing permission from established fact.
2. Current Focus or exploration Legacy, active seat, phase, and legal actions.
3. The seat's persona and public table preferences.
4. Selected card context and relevant chronological neighbors.
5. Retrieved established facts, Legacies, and provenance, with beliefs/hearsay labeled separately.
6. Recent public play; during Scenes, the character authority and permitted actions for that seat.

The agent proposes a typed action. The engine validates structural permissions, presents review when configured, and commits accepted content. Semantic consistency and relevance remain visible table judgments. Outside collaborative setup and played Scenes, agents must not coach other players' fiction. Retrieval provides continuity without turning unspecified details into invented constraints.

## Next slices

1. Delivered: chronological insertion and explicit bookend bounds; structured Palette passes, per-seat First Pass, and first-Lens selection.
2. Delivered: both Lens closing pairs and owned Legacy retention/replacement/preservation with a separate active exploration target. Completed dictated-only Scene exploration is enforced.
3. Delivered: dictated completion, played cast/thought/play/closure/Tone phases, character-authority fields, and recorded Push workflow with table review of semantic/special cases and automatic setup-order ties.
4. Delivered: versioned acceptance snapshots, immutable card content history, explicit correction/flow-undo scope, and session pause/resume with last-Focus intent.
5. Provider-neutral agent execution and retrieval inspection with per-seat autonomy settings.
6. Export/import and read-only history sharing.

The existing persistent setup, cards, round loop, flow-only undo, and deletion are foundation work. See the rules audit and acceptance gates before extending their behavior.

Source audit and reference tools: see [SOURCE_AUDIT.md](SOURCE_AUDIT.md). One versioned Explorer Oracle accelerates Big Picture drafting; app-authored Palette examples fill normal Palette drafts. The Godborn history is a separate searchable reference library, with source provenance and unresolved labels retained. Explorer alternate game variants remain future scope.
