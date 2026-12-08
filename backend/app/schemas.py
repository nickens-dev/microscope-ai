"""Pydantic schemas used by the Microscope AI HTTP API.

Request schemas describe data clients are allowed to submit. Response schemas
describe data returned by the server, including server-owned identifiers,
seat assignments, status, and timestamps.

Python attributes use snake_case. JSON properties use camelCase aliases where
needed, such as ``big_picture`` becoming ``bigPicture``.
"""

from typing import Literal
from enum import StrEnum
from datetime import datetime
from uuid import UUID, uuid5, NAMESPACE_URL
from pydantic import BaseModel, Field, model_validator

# ---------------------------------------------------------------------------
# ENUMERATIONS
# ---------------------------------------------------------------------------

class PlayerController(StrEnum):
    """Identify whether a seat is controlled by a human or an AI agent."""

    HUMAN = "human"
    AI = "ai"

class GameStatus(StrEnum):
    """Represent the current lifecycle phase of a game."""

    SETUP = "setup"
    ACTIVE = "active"
    COMPLETE = "complete"

# ---------------------------------------------------------------------------
# REQUEST MODELS
# ---------------------------------------------------------------------------

class CreatePlayerInput(BaseModel):
    """Describe one player seat supplied while creating a game.

    AI players require a meaningful persona prompt. Human players cannot have
    a persona prompt because their decisions are entered manually.
    """

    name: str = Field(min_length=1)
    controller: PlayerController
    persona_prompt: str | None = Field(
        default=None,
        min_length=1,
        alias="personaPrompt"
    )

    model_config = {
        "populate_by_name": True,
    }

    @model_validator(mode='after')
    def validate_persona_prompt(self):
        """Enforce persona-prompt rules for the selected controller type."""

        if self.controller == PlayerController.AI:
            if not self.persona_prompt or not self.persona_prompt.strip():
                raise ValueError("AI players must have a persona prompt.")
        if self.controller ==  PlayerController.HUMAN:
            if self.persona_prompt is not None:
                raise ValueError("Human players cannot have a persona prompt.")
        return self

class CreateGameInput(BaseModel):
    """Describe client-supplied data for creating a new game.

    A game requires a title, a big picture, and between two and five players.
    Player list order determines the initial seat order.
    """

    title: str = Field(min_length=1)
    big_picture: str = Field(
        alias="bigPicture"
    )
    players: list[CreatePlayerInput] = Field(
        min_length=2,
        max_length=5
    )

    model_config = {
        "populate_by_name": True,
    }

# ---------------------------------------------------------------------------
# RESPONSE MODELS
# ---------------------------------------------------------------------------

class PlayerResponse(BaseModel):
    """Represent a player seat returned by the API.

    The server creates the player ID and assigns the seat number.
    """

    id: UUID
    seat: int = Field(ge=1, le=5)
    name: str
    controller: PlayerController
    persona_prompt: str | None = Field(
        default=None,
        alias="personaPrompt"
    )

    model_config = {
        "populate_by_name": True,
        "from_attributes": True,
    }

class GameResponse(BaseModel):
    """Represent a game returned by the API.

    This model combines accepted setup data with server-owned identifiers,
    lifecycle status, ordered player seats, and timestamps.
    """

    id: UUID
    title: str
    status: GameStatus
    big_picture: str = Field(
        min_length=1,
        alias="bigPicture"
    )
    players: list[PlayerResponse]
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")

    model_config = {
        "populate_by_name": True,
        "from_attributes": True,
    }

class CardType(StrEnum):
    PERIOD = "Period"
    EVENT = "Event"
    SCENE = "Scene"


class CardTone(StrEnum):
    LIGHT = "light"
    DARK = "dark"


class CardContentInput(BaseModel):
    """Editable card content. Parent, type, and order are server-validated."""

    title: str = Field(min_length=1, max_length=200)
    summary: str = ""
    body: str = ""
    notes: str = ""
    tone: CardTone = CardTone.LIGHT

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def validate_title(self):
        self.title = self.title.strip()
        if not self.title:
            raise ValueError("Card title cannot be blank.")
        return self


class UpdateCardInput(CardContentInput):
    expectedRevision: int = Field(ge=0)
    correctionReason: str = Field(default="", max_length=2000)


class CreateCardInput(CardContentInput):
    type: CardType
    parent_id: UUID | None = Field(default=None, alias="parentId")
    before_id: UUID | None = Field(default=None, alias="beforeId")

    model_config = {"populate_by_name": True, "extra": "forbid"}


class CardResponse(CardContentInput):
    id: UUID
    game_id: UUID = Field(alias="gameId")
    parent_id: UUID | None = Field(alias="parentId")
    type: CardType
    position: int
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")
    revision: int = 0
    creatorSeat: int | None = None
    creationRound: int | None = None
    creationStep: str | None = None
    accepted: bool = False

    model_config = {"populate_by_name": True, "from_attributes": True}


class PaletteEntry(BaseModel):
    seat: int = Field(ge=1, le=5)
    passNumber: int = Field(ge=1)
    kind: Literal["yes", "no"]
    text: str


class LegacyChange(BaseModel):
    kind: Literal["designated", "retained", "replaced", "preserved", "assigned"]
    roundNumber: int
    fromSeat: int | None = None
    toSeat: int | None = None


class LegacyRecord(BaseModel):
    id: str
    subject: str
    status: Literal["active", "retired", "unassigned"] = "active"
    ownerSeat: int | None = None
    sourceCardIds: list[str] = Field(default_factory=list)
    sourceRound: int | None = None
    history: list[LegacyChange] = Field(default_factory=list)


class SceneCast(BaseModel):
    seat: int
    character: str
    role: Literal["main", "time", "background"] = "main"
    requiredCharacter: str | None = None


class SceneEntry(BaseModel):
    id: str
    seat: int
    kind: Literal["character_action", "character_fate", "world", "secondary", "belief", "hearsay", "thought", "dictation", "push_result"]
    text: str
    targetSeat: int | None = None
    perception: str = ""


class PushSupport(BaseModel):
    proposalId: str
    strength: int = Field(ge=1, le=5)


class PushState(BaseModel):
    targetId: str | None = None
    proposals: list[dict] = Field(default_factory=list)
    votes: list[dict] = Field(default_factory=list)
    votedSeats: list[int] = Field(default_factory=list)
    totals: dict[str, int] = Field(default_factory=dict)
    winnerId: str | None = None
    ruling: str = ""
    unseenFact: bool = False
    changesKnowledge: bool = False
    affectedSeats: list[int] = Field(default_factory=list)
    knowledgeConsents: list[int] = Field(default_factory=list)
    scope: str = "world"
    enactmentMode: Literal["narrate", "play"] | None = None


class SceneState(BaseModel):
    cardId: str
    mode: Literal["dictated", "played"]
    phase: Literal["dictation", "cast", "thoughts", "play", "push_proposals", "push_votes", "push_resolve", "closure", "tone", "complete"]
    creatorSeat: int
    roundNumber: int
    creationStep: str
    creationSession: int | None = None
    question: str
    setting: str
    requiredCharacters: list[str] = Field(default_factory=list)
    bannedCharacters: list[str] = Field(default_factory=list)
    order: list[int] = Field(default_factory=list)
    cast: list[SceneCast] = Field(default_factory=list)
    thoughts: list[SceneEntry] = Field(default_factory=list)
    transcript: list[SceneEntry] = Field(default_factory=list)
    answer: str = ""
    moot: bool = False
    mootReason: str = ""
    closureConfirmations: list[int] = Field(default_factory=list)
    toneViews: dict[str, Literal["light", "dark", "ambiguous"]] = Field(default_factory=dict)
    tone: Literal["light", "dark"] | None = None
    toneBasis: str = ""
    push: PushState | None = None
    pushes: list[PushState] = Field(default_factory=list)
    setupHistory: list[dict] = Field(default_factory=list)


class SceneCommand(BaseModel):
    kind: Literal["begin", "revise_setup", "dictate", "cast", "thought", "narrate", "start_push", "propose", "open_vote", "vote", "consent_push", "resolve_push", "request_close", "confirm_close", "tone", "complete", "correct"]
    cardId: UUID
    seat: int = Field(ge=1, le=5)
    mode: Literal["dictated", "played"] = "dictated"
    question: str = Field(default="", max_length=2000)
    setting: str = Field(default="", max_length=10000)
    text: str = Field(default="", max_length=20000)
    answer: str = Field(default="", max_length=10000)
    requiredCharacters: list[str] = Field(default_factory=list, max_length=2)
    bannedCharacters: list[str] = Field(default_factory=list, max_length=2)
    character: str = Field(default="", max_length=2000)
    role: Literal["main", "time", "background"] = "main"
    requiredCharacter: str | None = None
    entryKind: Literal["character_action", "character_fate", "world", "secondary", "belief", "hearsay"] = "character_action"
    perception: str = Field(default="", max_length=2000)
    pushScope: Literal["world", "secondary", "character_perception", "character_fate", "unseen"] = "world"
    resolutionMode: Literal["narrate", "play"] = "play"
    targetSeat: int | None = Field(default=None, ge=1, le=5)
    targetId: UUID | None = None
    proposalId: UUID | None = None
    supports: list[PushSupport] = Field(default_factory=list, max_length=2)
    reviewedRules: bool = False
    unseenFact: bool = False
    changesKnowledge: bool = False
    affectedSeats: list[int] = Field(default_factory=list, max_length=5)
    moot: bool = False
    agree: bool = True
    tone: Literal["light", "dark", "ambiguous"] = "ambiguous"
    tableTone: Literal["light", "dark", "ambiguous"] | None = None
    reason: str = Field(default="", max_length=2000)
    model_config = {"extra": "forbid"}


class FlowState(BaseModel):
    step: Literal["setup", "declare_focus", "lens_creates", "table_creates", "lens_finishes", "choose_legacy", "preserve_legacy", "select_legacy", "explore_legacy", "complete"] = "setup"
    roundNumber: int = 1
    lensSeat: int = 1
    activeSeat: int = 1
    tableIndex: int = 0
    focus: str = ""
    legacy: str = ""
    legacies: list[str] = Field(default_factory=list)
    paletteYes: str = ""
    paletteNo: str = ""
    existingCardIds: list[str] = Field(default_factory=list)
    usedCardIds: list[str] = Field(default_factory=list)
    setupPhase: Literal["bookends", "palette", "first_pass", "choose_lens", "done"] = "bookends"
    startingPeriodId: str | None = None
    endingPeriodId: str | None = None
    paletteEntries: list[PaletteEntry] = Field(default_factory=list)
    palettePass: int = 1
    paletteParticipants: list[int] = Field(default_factory=list)
    paletteDeclined: bool = False
    firstPassCards: dict[str, str] = Field(default_factory=dict)
    roundCardIds: list[str] = Field(default_factory=list)
    legacyRecords: list[LegacyRecord] = Field(default_factory=list)
    designatedLegacyId: str | None = None
    explorationLegacyId: str | None = None
    pendingLegacyId: str | None = None
    pendingLegacyOwnerSeat: int | None = None
    legacyResumeBaseline: bool = False
    scenes: dict[str, SceneState] = Field(default_factory=dict)
    activeSceneId: str | None = None
    sessionStatus: Literal["running", "paused"] = "running"
    sessionNumber: int = 1
    stopAfterRound: bool = False

    @model_validator(mode="before")
    @classmethod
    def upgrade_string_legacies(cls, value):
        if isinstance(value, dict) and "legacyRecords" not in value:
            value = dict(value)
            # Old strings provide no ownership evidence. Keep them available for
            # explicit table assignment instead of silently inventing owners.
            value["legacyRecords"] = [LegacyRecord(
                id=str(uuid5(NAMESPACE_URL, f"microscope-legacy:{subject}")),
                subject=subject, status="unassigned",
            ).model_dump() for subject in dict.fromkeys(value.get("legacies", []))]
            if value.get("step") == "explore_legacy":
                value["step"] = "select_legacy"
                value["legacyResumeBaseline"] = True
        return value


class FlowCommand(BaseModel):
    action: Literal["start", "set_bookends", "palette_entry", "palette_decline", "first_pass", "set_focus", "advance", "set_legacy", "keep_legacy", "preserve_legacy", "finish_replacement", "select_legacy", "assign_legacy", "scene", "pause", "resume", "plan_pause", "finish", "undo"]
    expectedRevision: int = Field(ge=0)
    text: str = Field(default="", max_length=2000)
    cardIds: list[UUID] = Field(default_factory=list, max_length=2)
    cardVersions: dict[str, int] = Field(default_factory=dict)
    paletteYes: str = Field(default="", max_length=10000)
    paletteNo: str = Field(default="", max_length=10000)
    seat: int | None = Field(default=None, ge=1, le=5)
    paletteKind: Literal["yes", "no"] = "yes"
    legacyId: UUID | None = None
    sourceCardIds: list[UUID] = Field(default_factory=list, max_length=100)
    scene: SceneCommand | None = None
    stopAfterRound: bool = True
    model_config = {"extra": "forbid"}


class FlowActionResponse(BaseModel):
    revision: int
    kind: str
    payload: dict
    roundNumber: int
    activeSeat: int
    createdAt: datetime


class FlowResponse(BaseModel):
    revision: int
    state: FlowState
    canUndo: bool
    recentActions: list[FlowActionResponse]
