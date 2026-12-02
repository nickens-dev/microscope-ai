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
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.database import Base, engine, get_database_session
from app.flow import router as flow_router
from app.models import CardModel, GameModel, PlayerModel, utc_now
from app.schemas import (
    CardContentInput, CardResponse, CreateCardInput,
    CreateGameInput,
    GameResponse,
    GameStatus,
)

# ---------------------------------------------------------------------------
# APPLICATION CONFIGURATION
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Microscope AI API",
    version="1.0.0"
)

app.include_router(flow_router)
Base.metadata.create_all(bind=engine)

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


# Card parents and types are immutable in this slice. Siblings append in order.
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
    return [CardResponse.model_validate(card) for card in cards]


@app.post("/api/games/{game_id}/cards", response_model=CardResponse, status_code=201)
def create_card(game_id: UUID, card: CreateCardInput, session: Session = Depends(get_database_session)) -> CardResponse:
    game = require_game(game_id, session)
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

    last_position = session.scalar(select(func.max(CardModel.position)).where(
        CardModel.game_id == str(game_id), CardModel.parent_id == parent_id,
    ))
    created = CardModel(
        game_id=str(game_id), parent_id=parent_id, type=card.type.value,
        title=card.title, summary=card.summary, body=card.body,
        notes=card.notes, tone=card.tone.value,
        position=0 if last_position is None else last_position + 1,
    )
    session.add(created)
    game.updated_at = utc_now()
    session.commit()
    session.refresh(created)
    return CardResponse.model_validate(created)


@app.put("/api/games/{game_id}/cards/{card_id}", response_model=CardResponse)
def update_card(game_id: UUID, card_id: UUID, content: CardContentInput, session: Session = Depends(get_database_session)) -> CardResponse:
    game = require_game(game_id, session)
    card = session.get(CardModel, str(card_id))
    if card is None or card.game_id != str(game_id):
        raise HTTPException(status_code=404, detail="Card not found in this game")
    for field, value in content.model_dump().items():
        setattr(card, field, value)
    game.updated_at = utc_now()
    session.commit()
    session.refresh(card)
    return CardResponse.model_validate(card)
