"""SQLAlchemy database models for persisted Microscope games."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import CheckConstraint, DateTime, JSON, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

# ---------------------------------------------------------------------------
# UTILS
# ---------------------------------------------------------------------------

def utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp."""

    return datetime.now(timezone.utc)

# ---------------------------------------------------------------------------
# MODELS
# ---------------------------------------------------------------------------

class GameModel(Base):
    """Database representation of one Microscope game."""

    __tablename__ = "games"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    big_picture: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="setup",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )

    players: Mapped[list[PlayerModel]] = relationship(
        back_populates="game",
        cascade="all, delete-orphan",
        order_by="PlayerModel.seat",
    )

    cards: Mapped[list[CardModel]] = relationship(
        back_populates="game",
        cascade="all, delete-orphan",
        order_by="CardModel.position",
    )

    flow: Mapped[FlowModel | None] = relationship(back_populates="game", cascade="all, delete-orphan", uselist=False)
    flow_actions: Mapped[list[FlowActionModel]] = relationship(back_populates="game", cascade="all, delete-orphan")
    card_revisions: Mapped[list[CardRevisionModel]] = relationship(viewonly=True)
    contributions: Mapped[list[ContributionModel]] = relationship(cascade="all, delete-orphan")


class PlayerModel(Base):
    """Database representation of one ordered player seat."""

    __tablename__ = "players"

    __table_args__ = (
        UniqueConstraint(
            "game_id",
            "seat",
            name="uq_players_game_seat",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    game_id: Mapped[str] = mapped_column(
        ForeignKey("games.id"),
        nullable=False,
        index=True,
    )

    seat: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    controller: Mapped[str] = mapped_column(String(20), nullable=False)
    persona_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)

    game: Mapped[GameModel] = relationship(
        back_populates="players",
    )

class CardModel(Base):
    """A persisted Period, Event, or Scene belonging to one game."""

    __tablename__ = "cards"
    __table_args__ = (
        CheckConstraint("type IN ('Period', 'Event', 'Scene')", name="ck_card_type"),
        CheckConstraint("tone IN ('light', 'dark')", name="ck_card_tone"),
        CheckConstraint("position >= 0", name="ck_card_position"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    game_id: Mapped[str] = mapped_column(ForeignKey("games.id"), nullable=False, index=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("cards.id", deferrable=True, initially="DEFERRED"), nullable=True, index=True)
    type: Mapped[str] = mapped_column(String(10), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tone: Mapped[str] = mapped_column(String(10), nullable=False, default="light")
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    game: Mapped[GameModel] = relationship(back_populates="cards")
    revisions: Mapped[list[CardRevisionModel]] = relationship(cascade="all, delete-orphan")


class FlowModel(Base):
    """Versioned turn state; a separate table preserves existing game schemas."""
    __tablename__ = "game_flows"
    game_id: Mapped[str] = mapped_column(ForeignKey("games.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    state: Mapped[dict] = mapped_column(JSON, nullable=False)
    game: Mapped[GameModel] = relationship(back_populates="flow")


class FlowActionModel(Base):
    """Append-only flow transitions, including compensating undo actions."""
    __tablename__ = "flow_actions"
    __table_args__ = (UniqueConstraint("game_id", "revision", name="uq_flow_action_revision"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    game_id: Mapped[str] = mapped_column(ForeignKey("games.id"), nullable=False, index=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    before: Mapped[dict] = mapped_column(JSON, nullable=False)
    after: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    game: Mapped[GameModel] = relationship(back_populates="flow_actions")


class CardRevisionModel(Base):
    __tablename__ = "card_revisions"
    __table_args__ = (UniqueConstraint("card_id", "version", name="uq_card_revision_version"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    game_id: Mapped[str] = mapped_column(ForeignKey("games.id"), nullable=False, index=True)
    card_id: Mapped[str] = mapped_column(ForeignKey("cards.id", ondelete="CASCADE"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    actor_seat: Mapped[int | None] = mapped_column(Integer, nullable=True)
    round_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    step: Mapped[str] = mapped_column(String(30), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    content: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class ContributionModel(Base):
    __tablename__ = "contributions"
    __table_args__ = (UniqueConstraint("game_id", "action_revision", name="uq_contribution_action"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    game_id: Mapped[str] = mapped_column(ForeignKey("games.id"), nullable=False, index=True)
    action_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    seat: Mapped[int] = mapped_column(Integer, nullable=False)
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    step: Mapped[str] = mapped_column(String(30), nullable=False)
    focus: Mapped[str] = mapped_column(Text, nullable=False, default="")
    legacy_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    snapshots: Mapped[list] = mapped_column(JSON, nullable=False)
    withdrawn_at_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class ReferenceResourceModel(Base):
    __tablename__ = "reference_resources"
    id: Mapped[str] = mapped_column(String(100),primary_key=True)
    kind: Mapped[str] = mapped_column(String(20),nullable=False)
    title: Mapped[str] = mapped_column(String(200),nullable=False)
    source_hash: Mapped[str] = mapped_column(String(64),nullable=False)
    data: Mapped[dict] = mapped_column(JSON,nullable=False)
    cards: Mapped[list[ReferenceCardModel]] = relationship(cascade="all, delete-orphan",order_by="ReferenceCardModel.ordinal")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,default=utc_now)


class ReferenceCardModel(Base):
    __tablename__ = "reference_cards"
    id: Mapped[str] = mapped_column(String(36),primary_key=True)
    resource_id: Mapped[str] = mapped_column(ForeignKey("reference_resources.id"),nullable=False,index=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("reference_cards.id",deferrable=True,initially="DEFERRED"),nullable=True)
    kind: Mapped[str] = mapped_column(String(10),nullable=False)
    title: Mapped[str] = mapped_column(String(300),nullable=False)
    body: Mapped[str] = mapped_column(Text,nullable=False)
    author: Mapped[str | None] = mapped_column(String(100),nullable=True)
    ordinal: Mapped[int] = mapped_column(Integer,nullable=False)
    position: Mapped[int] = mapped_column(Integer,nullable=False)
    data: Mapped[dict] = mapped_column(JSON,nullable=False)
