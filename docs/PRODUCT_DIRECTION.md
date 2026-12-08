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

The current database persists games/players, generic card content, flow snapshots, and flow actions. It does not yet implement the complete target model.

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
2. Delivered: both Lens closing pairs and owned Legacy retention/replacement/preservation with a separate active exploration target. Dictated-only Scene exploration awaits Scene mode/completion.
3. Dictated Scene completion, then played Scene setup, character authority, and Push.
4. Contribution provenance, correction/undo scope, and session pause/resume.
5. Provider-neutral agent execution and retrieval inspection with per-seat autonomy settings.
6. Export/import and read-only history sharing.

The existing persistent setup, cards, round loop, flow-only undo, and deletion are foundation work. See the rules audit and acceptance gates before extending their behavior.
