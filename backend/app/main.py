"""FastAPI application and HTTP route definitions for Microscope AI.

This module creates the FastAPI application and defines the public HTTP
endpoints exposed by the backend.

The route layer is currently responsible for:

- Reporting service health.
- Validating game-creation requests with Pydantic schemas.
- Assigning server-owned game and player values.
- Returning a documented response model.
"""

from uuid import UUID

from fastapi import FastAPI, HTTPException, Response, status, Depends
from sqlalchemy import func, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session, selectinload

from app.database import Base, engine, get_database_session
from app.flow import router as flow_router
from app.reference import router as reference_router, seed_library
from app.models import CardModel, GameModel, PlayerModel, FlowModel, CardRevisionModel, ContributionModel, utc_now
from app.provenance import card_response, record_version, version_for, ensure_baseline, was_accepted, contribution_response
from app.schemas import (
    CardContentInput, UpdateCardInput, CardResponse, CreateCardInput,
    CreateGameInput,
    GameResponse,
    GameStatus,
    FlowState,
)

# ---------------------------------------------------------------------------
# APPLICATION CONFIGURATION
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Microscope AI API",
    version="1.0.0"
)

app.include_router(flow_router)
app.include_router(reference_router)
Base.metadata.create_all(bind=engine)
seed_library(engine)

# ---------------------------------------------------------------------------
# HEALTH ROUTES
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health_check() -> dict[str, str]:
    """Return a basic API availability result.

    This endpoint verifies that the FastAPI process is running and can serve
    requests. It does not currently check a database or external dependency.
    """
    return {"status": "ok"}

# ---------------------------------------------------------------------------
# GAME ROUTES
# ---------------------------------------------------------------------------

@app.post(
    "/api/games",
    response_model=GameResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_game(
        game: CreateGameInput,
        session: Session = Depends(get_database_session),
) -> GameResponse:
    """Validate a game setup and construct its initial representation.

    Player seats are assigned in request order, beginning with seat 1. Game
    and player identifiers, initial status, and timestamps are owned by the
    server rather than accepted from the client.

    The returned game and its players are persisted in SQLite.
    """
    created_game = GameModel(
        title=game.title,
        big_picture=game.big_picture,
        status=GameStatus.SETUP.value,
    )

    created_game.players = [
        PlayerModel(
            seat=seat,
            name=player.name,
            controller=player.controller.value,
            persona_prompt=player.persona_prompt,
        )
        for seat, player, in enumerate(game.players, start=1)
    ]

    session.add(created_game)
    session.commit()
    session.refresh(created_game)

    return GameResponse.model_validate(created_game)

@app.get("/api/games", response_model=list[GameResponse])
def list_games(session: Session = Depends(get_database_session)) -> list[GameResponse]:
    """List saved games, newest first, with their ordered player seats."""
    statement = (
        select(GameModel)
        .options(selectinload(GameModel.players))
        .order_by(GameModel.updated_at.desc(), GameModel.id.desc())
    )
    return [GameResponse.model_validate(game) for game in session.scalars(statement)]


@app.get(
    "/api/games/{game_id}",
    response_model=GameResponse,
)
def get_game(
        game_id: UUID,
        session: Session = Depends(get_database_session),
) -> GameResponse:
    """Return one game by its server-generated identifier."""
    statement = (
        select(GameModel)
        .options(selectinload(GameModel.players))
        .where(GameModel.id == str(game_id))
    )
    game = session.scalar(statement)

    if game is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Game not found",
        )

    return GameResponse.model_validate(game)

@app.delete("/api/games/{game_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_game(
    game_id: UUID,
    session: Session = Depends(get_database_session),
) -> Response:
    """Permanently delete a saved game, its cards, and its player seats."""
    game = session.get(GameModel, str(game_id))
    if game is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Game not found")

    session.delete(game)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Card parents and types are immutable; insertion preserves sibling chronology.
def require_game(game_id: UUID, session: Session) -> GameModel:
    game = session.get(GameModel, str(game_id))
    if game is None:
        raise HTTPException(status_code=404, detail="Game not found")
    return game


@app.get("/api/games/{game_id}/cards", response_model=list[CardResponse])
def list_cards(game_id: UUID, session: Session = Depends(get_database_session)) -> list[CardResponse]:
    require_game(game_id, session)
    cards = session.scalars(
        select(CardModel).where(CardModel.game_id == str(game_id))
        .order_by(CardModel.position, CardModel.created_at, CardModel.id)
    )
    return [card_response(card, session) for card in cards]


@app.post("/api/games/{game_id}/cards", response_model=CardResponse, status_code=201)
def create_card(game_id: UUID, card: CreateCardInput, session: Session = Depends(get_database_session)) -> CardResponse:
    game = require_game(game_id, session)
    # Serialize insertion and flow commands before reading positions or bounds.
    session.execute(insert(FlowModel).values(game_id=str(game_id), revision=0, state=FlowState().model_dump()).on_conflict_do_nothing(index_elements=["game_id"]))
    session.expire_all()
    state = FlowState.model_validate(session.get(FlowModel, str(game_id)).state)
    if state.sessionStatus == "paused" or state.activeSceneId:
        session.rollback()
        raise HTTPException(422, "Resume the session and complete any active Scene before creating another card.")
    parent_id = str(card.parent_id) if card.parent_id else None
    if parent_id is None:
        expected_type = "Period"
    else:
        parent = session.get(CardModel, parent_id)
        if parent is None or parent.game_id != str(game_id):
            raise HTTPException(status_code=404, detail="Parent card not found in this game")
        expected_type = {"Period": "Event", "Event": "Scene"}.get(parent.type)
    if card.type != expected_type:
        raise HTTPException(status_code=422, detail="Cards must follow History → Period → Event → Scene")

    def reject(message):
        session.rollback()
        raise HTTPException(422, message)

    if state.step == "setup" and card.type == "Scene":
        reject("Scenes are not allowed during setup. First Pass uses Periods or Events only.")
    siblings = list(session.scalars(select(CardModel).where(
        CardModel.game_id == str(game_id), CardModel.parent_id == parent_id,
    ).order_by(CardModel.position)))
    before = next((s for s in siblings if s.id == str(card.before_id)), None) if card.before_id else None
    if card.before_id and before is None:
        reject("The placement card must be a sibling in this history.")
    position = before.position if before else (siblings[-1].position + 1 if siblings else 0)
    if card.type == "Period" and state.startingPeriodId:
        start = session.get(CardModel, state.startingPeriodId)
        end = session.get(CardModel, state.endingPeriodId)
        if not start or not end or not start.position < position <= end.position:
            reject("Place new Periods after the starting bookend and before the ending bookend.")
    session.execute(update(CardModel).where(
        CardModel.game_id == str(game_id), CardModel.parent_id == parent_id,
        CardModel.position >= position,
    ).values(position=CardModel.position + 1))
    created = CardModel(
        game_id=str(game_id), parent_id=parent_id, type=card.type.value,
        title=card.title, summary=card.summary, body=card.body,
        notes=card.notes, tone=card.tone.value,
        position=position,
    )
    session.add(created)
    session.flush()
    record_version(created, state, session, reason="Draft created", new=True)
    game.updated_at = utc_now()
    session.commit()
    session.refresh(created)
    return card_response(created, session)


@app.put("/api/games/{game_id}/cards/{card_id}", response_model=CardResponse)
def update_card(game_id: UUID, card_id: UUID, content: UpdateCardInput, session: Session = Depends(get_database_session)) -> CardResponse:
    game = require_game(game_id, session)
    session.execute(insert(FlowModel).values(game_id=str(game_id), revision=0, state=FlowState().model_dump()).on_conflict_do_nothing(index_elements=["game_id"]))
    session.expire_all()
    state = FlowState.model_validate(session.get(FlowModel, str(game_id)).state)
    def reject(message, code=422):
        session.rollback()
        raise HTTPException(code, message)
    if state.sessionStatus == "paused" or state.activeSceneId:
        reject("Resume the session and complete any active Scene before editing cards.")
    card = session.get(CardModel, str(card_id))
    if card is None or card.game_id != str(game_id):
        raise HTTPException(status_code=404, detail="Card not found in this game")
    if getattr(content, "expectedRevision", version_for(card, session)) != version_for(card, session):
        reject("Card changed. Reload before saving your edits.", 409)
    reason = getattr(content, "correctionReason", "").strip()
    if was_accepted(card, session) and not reason:
        reject("This card has accepted history. Record a correction reason; accepted snapshots remain unchanged.")
    scene = state.scenes.get(card.id)
    if scene and scene.phase == "complete" and any(getattr(content, field) != getattr(card, field) for field in ("summary", "body", "tone")):
        reject("Use the Scene correction controls to change a completed Scene's result or Tone.")
    ensure_baseline(card, session)
    for field, value in content.model_dump(exclude={"expectedRevision", "correctionReason"}).items():
        setattr(card, field, value)
    record_version(card, state, session, reason=reason or "Draft edited", scene=scene)
    game.updated_at = utc_now()
    session.commit()
    session.refresh(card)
    return card_response(card, session)


@app.get("/api/games/{game_id}/contributions")
def list_contributions(game_id: UUID, session: Session = Depends(get_database_session)):
    require_game(game_id, session)
    return [contribution_response(record) for record in session.scalars(select(ContributionModel).where(
        ContributionModel.game_id == str(game_id)).order_by(ContributionModel.action_revision))]


@app.get("/api/games/{game_id}/cards/{card_id}/versions")
def card_versions(game_id: UUID, card_id: UUID, session: Session = Depends(get_database_session)):
    require_game(game_id, session)
    card = session.get(CardModel, str(card_id))
    if card is None or card.game_id != str(game_id):
        raise HTTPException(404, "Card not found in this game")
    return [{"version": item.version, "actorSeat": item.actor_seat, "roundNumber": item.round_number,
        "step": item.step, "reason": item.reason, "content": item.content, "createdAt": item.created_at.isoformat()}
        for item in session.scalars(select(CardRevisionModel).where(CardRevisionModel.card_id == card.id).order_by(CardRevisionModel.version))]
