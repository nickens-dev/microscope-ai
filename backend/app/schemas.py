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
    action: Literal["start", "set_bookends", "palette_entry", "palette_decline", "first_pass", "set_focus", "advance", "set_legacy", "keep_legacy", "preserve_legacy", "finish_replacement", "select_legacy", "assign_legacy", "finish", "undo"]
    expectedRevision: int = Field(ge=0)
    text: str = Field(default="", max_length=2000)
    cardIds: list[UUID] = Field(default_factory=list, max_length=2)
    paletteYes: str = Field(default="", max_length=10000)
    paletteNo: str = Field(default="", max_length=10000)
    seat: int | None = Field(default=None, ge=1, le=5)
    paletteKind: Literal["yes", "no"] = "yes"
    legacyId: UUID | None = None
    sourceCardIds: list[UUID] = Field(default_factory=list, max_length=100)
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
