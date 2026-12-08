"""Persisted, server-validated Lens-round transitions."""
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session
from app.database import get_database_session
from app.models import CardModel, FlowModel, FlowActionModel, GameModel, ContributionModel, utc_now
from app.scenes import apply_scene
from app.provenance import accept_contribution, version_for
from app.schemas import FlowCommand, FlowResponse, FlowState, FlowActionResponse, PaletteEntry, LegacyRecord, LegacyChange

router = APIRouter(prefix="/api/games/{game_id}/flow", tags=["Game flow"])
CONTRIBUTION_STEPS = {"lens_creates", "table_creates", "lens_finishes", "explore_legacy"}


def require_game(game_id, session):
    game = session.get(GameModel, str(game_id))
    if game is None:
        raise HTTPException(404, "Game not found")
    return game


def actions_for(game_id, session):
    return list(session.scalars(select(FlowActionModel).where(FlowActionModel.game_id == str(game_id)).order_by(FlowActionModel.revision)))


def undo_target(actions):
    undone = {action.payload["targetRevision"] for action in actions if action.kind == "undo"}
    return next((action for action in reversed(actions) if action.kind not in {"undo", "scene", "pause", "resume", "plan_pause"} and action.revision not in undone), None)


def load_state(raw, actions):
    state = FlowState.model_validate(raw)
    if "roundCardIds" not in raw:
        # Resume an older in-progress Focus from its accepted contributions.
        undone = {a.payload["targetRevision"] for a in actions if a.kind == "undo"}
        state.roundCardIds = list(dict.fromkeys(
            id for a in actions if a.kind == "advance" and a.revision not in undone
            and a.before["roundNumber"] == state.roundNumber
            and a.before["step"] in {"lens_creates", "table_creates", "lens_finishes"}
            for id in a.payload.get("cardIds", [])
        ))
    state.legacies = [item.subject for item in state.legacyRecords if item.status == "active"]
    return state


def response_for(game_id, session):
    flow = session.get(FlowModel, str(game_id))
    actions = actions_for(game_id, session)
    state = load_state(flow.state, actions) if flow else FlowState()
    hidden = {id for id,scene in state.scenes.items() if scene.phase == "push_votes"}
    for id in hidden:
        state.scenes[id].push.votes = []
    def public_payload(action):
        payload = dict(action.payload)
        if action.kind == "scene" and payload.get("scene", {}).get("kind") == "vote":
            payload["scene"] = {"kind":"vote", "cardId":payload["scene"]["cardId"], "seat":payload["scene"]["seat"]}
        return payload
    return FlowResponse(revision=flow.revision if flow else 0, state=state,
        canUndo=undo_target(actions) is not None and not state.activeSceneId and state.sessionStatus == "running",
        recentActions=[FlowActionResponse(revision=a.revision, kind=a.kind, payload=public_payload(a),
            roundNumber=a.before["roundNumber"], activeSeat=a.before["activeSeat"], createdAt=a.created_at) for a in actions[-20:]])


@router.get("", response_model=FlowResponse)
def get_flow(game_id: UUID, session: Session = Depends(get_database_session)):
    require_game(game_id, session)
    return response_for(game_id, session)


@router.post("/actions", response_model=FlowResponse)
def apply_flow_action(game_id: UUID, command: FlowCommand, session: Session = Depends(get_database_session)):
    game = require_game(game_id, session)
    # Acquire SQLite's write lock before reading the revision, including first-use races.
    session.execute(insert(FlowModel).values(game_id=str(game_id), revision=0, state=FlowState().model_dump()).on_conflict_do_nothing(index_elements=["game_id"]))
    session.expire_all()
    flow = session.get(FlowModel, str(game_id))
    if flow.revision != command.expectedRevision:
        session.rollback()
        raise HTTPException(409, "Game flow changed. Reload the flow before trying again.")
    actions = actions_for(game_id, session)
    before = load_state(flow.state, actions)
    state = before.model_copy(deep=True)
    cards = list(session.scalars(select(CardModel).where(CardModel.game_id == str(game_id))))
    card_map = {card.id: card for card in cards}
    players = len(game.players)
    others = [(state.lensSeat + offset - 1) % players + 1 for offset in range(1, players)]
    payload = {"text": command.text.strip(), "cardIds": [str(id) for id in command.cardIds]}

    def reject(message):
        session.rollback()
        raise HTTPException(422, message)

    def enter(step, seat):
        state.step = step
        state.activeSeat = seat
        if step in CONTRIBUTION_STEPS:
            state.existingCardIds = list(card_map)

    def owned_legacy(seat):
        return next((item for item in state.legacyRecords if item.status == "active" and item.ownerSeat == seat), None)

    def retire(item):
        state.pendingLegacyId = item.id
        state.pendingLegacyOwnerSeat = item.ownerSeat
        item.history.append(LegacyChange(kind="replaced", roundNumber=state.roundNumber, fromSeat=item.ownerSeat))
        item.ownerSeat = None
        item.status = "retired"

    def select_exploration():
        state.pendingLegacyId = None
        state.pendingLegacyOwnerSeat = None
        enter("select_legacy", state.activeSeat)

    if before.sessionStatus == "paused" and command.action != "resume":
        reject("This session is paused. Resume it before changing cards, Scenes, or turn progress.")
    if state.activeSceneId and command.action not in {"scene", "pause", "resume", "plan_pause"}:
        reject("Complete the active Scene before advancing or undoing the main turn.")
    if command.action in {"advance", "first_pass"}:
        ids = payload["cardIds"]
        if set(command.cardVersions) != set(ids):
            reject("Include the reviewed content version for each contribution card.")
        if any(id in card_map and command.cardVersions[id] != version_for(card_map[id], session) for id in ids):
            session.rollback()
            raise HTTPException(409, "A contribution card changed. Reload and review its current content before accepting it.")

    if command.action == "pause":
        if state.step == "complete":
            reject("This history is finished; undo its finish before starting another session.")
        state.sessionStatus = "paused"
    elif command.action == "resume":
        if state.sessionStatus != "paused":
            reject("This session is already running.")
        state.sessionStatus = "running"
        state.sessionNumber += 1
    elif command.action == "plan_pause":
        if state.step in {"setup", "complete"}:
            reject("Plan a last Focus after starting rounds.")
        state.stopAfterRound = command.stopAfterRound
        payload["stopAfterRound"] = command.stopAfterRound
    elif command.action == "scene":
        apply_scene(state, command, card_map, players, session, reject)
        payload["scene"] = command.scene.model_dump(mode="json")
        payload["seat"] = command.scene.seat
    elif command.action == "undo":
        target = undo_target(actions)
        if target is None:
            reject("There is no flow action to undo.")
        state = load_state(target.before, [a for a in actions if a.revision < target.revision])
        # Flow-only undo withdraws acceptance, never saved fiction/Scene content
        # or session controls that happened after the main-turn action.
        state.scenes, state.activeSceneId = before.scenes, before.activeSceneId
        state.sessionStatus, state.sessionNumber, state.stopAfterRound = before.sessionStatus, before.sessionNumber, before.stopAfterRound
        payload = {"targetRevision": target.revision}
    elif command.action == "set_bookends" and (state.step == "setup" and state.setupPhase == "bookends" or not state.startingPeriodId and state.step != "setup"):
        ids = payload["cardIds"]
        periods = sorted((c for c in cards if c.type == "Period"), key=lambda c: c.position)
        if len(ids) != 2 or ids[0] == ids[1] or any(id not in card_map or card_map[id].type != "Period" for id in ids):
            reject("Choose two distinct Periods, starting bookend first and ending bookend second.")
        if periods[0].id != ids[0] or periods[-1].id != ids[1]:
            reject("Bookends must be the earliest and latest Periods in this history.")
        if any(not (card_map[id].summary.strip() or card_map[id].body.strip()) for id in ids):
            reject("Give both bookends a description and choose their Tone before continuing.")
        state.startingPeriodId, state.endingPeriodId = ids
        if state.step == "setup":
            state.setupPhase = "palette"
    elif command.action in {"palette_entry", "palette_decline"} and state.step == "setup" and state.setupPhase == "palette":
        seat = command.seat
        if seat is None or seat > players or seat in state.paletteParticipants:
            reject("Choose a player who has not participated in this Palette pass.")
        payload.update(seat=seat, passNumber=state.palettePass, kind=command.paletteKind)
        if command.action == "palette_entry":
            if not payload["text"]:
                reject("Enter a Palette ingredient, or decline this pass.")
            state.paletteEntries.append(PaletteEntry(seat=seat, passNumber=state.palettePass, kind=command.paletteKind, text=payload["text"]))
        else:
            state.paletteDeclined = True
        state.paletteParticipants.append(seat)
        state.paletteYes = "\n".join(e.text for e in state.paletteEntries if e.kind == "yes")
        state.paletteNo = "\n".join(e.text for e in state.paletteEntries if e.kind == "no")
        if len(state.paletteParticipants) == players:
            if state.paletteDeclined:
                state.setupPhase = "first_pass"
                state.existingCardIds = list(card_map)
            else:
                state.palettePass += 1
                state.paletteParticipants = []
    elif command.action == "first_pass" and state.step == "setup" and state.setupPhase == "first_pass":
        seat = command.seat
        ids = payload["cardIds"]
        if seat is None or seat > players or str(seat) in state.firstPassCards:
            reject("Choose a player who has not completed their First Pass.")
        if len(ids) != 1 or ids[0] not in card_map or card_map[ids[0]].type not in {"Period", "Event"}:
            reject("First Pass requires exactly one new Period or Event; Scenes are not allowed.")
        if ids[0] in state.existingCardIds or ids[0] in state.usedCardIds:
            reject("Choose a new, unused First Pass card.")
        if not (card_map[ids[0]].summary.strip() or card_map[ids[0]].body.strip()):
            reject("Save a description and choose the card's Tone before recording First Pass.")
        state.firstPassCards[str(seat)] = ids[0]
        state.usedCardIds.extend(ids)
        payload["seat"] = seat
        if len(state.firstPassCards) == players:
            state.setupPhase = "choose_lens"
    elif command.action == "start" and state.step == "setup":
        if state.setupPhase != "choose_lens" or len(state.firstPassCards) != players or not state.startingPeriodId or not state.endingPeriodId:
            reject("Complete bookends, Palette participation, and every player's First Pass before starting rounds.")
        if command.seat is None or command.seat > players:
            reject("Choose the first Lens from the original players.")
        state.lensSeat = command.seat
        state.setupPhase = "done"
        payload["seat"] = command.seat
        enter("declare_focus", state.lensSeat)
    elif command.action == "set_focus" and state.step == "declare_focus":
        if not payload["text"]:
            reject("Enter a Focus for this round.")
        state.focus = payload["text"]
        state.roundCardIds = []
        state.designatedLegacyId = None
        state.explorationLegacyId = None
        enter("lens_creates", state.lensSeat)
    elif command.action == "set_legacy" and state.step == "choose_legacy":
        if not payload["text"]:
            reject("Name a specific subject from the completed Focus.")
        sources = [str(id) for id in command.sourceCardIds]
        if not sources or len(set(sources)) != len(sources) or any(id not in card_map or id not in state.roundCardIds for id in sources):
            reject("Cite accepted contribution cards from this Focus as the Legacy's source appearances.")
        if any(item.status == "active" and item.subject.casefold() == payload["text"].casefold() for item in state.legacyRecords):
            reject("That subject is already an active Legacy. Keep your own Legacy or choose a different subject.")
        previous = owned_legacy(state.activeSeat)
        if previous:
            retire(previous)
        legacy = LegacyRecord(id=str(uuid4()), subject=payload["text"], ownerSeat=state.activeSeat,
            sourceCardIds=sources, sourceRound=state.roundNumber,
            history=[LegacyChange(kind="designated", roundNumber=state.roundNumber, toSeat=state.activeSeat)])
        state.legacyRecords.append(legacy)
        state.designatedLegacyId = legacy.id
        payload.update(legacyId=legacy.id, sourceCardIds=sources, seat=state.activeSeat)
        enter("preserve_legacy" if previous else "select_legacy", state.activeSeat)
    elif command.action == "keep_legacy" and state.step == "choose_legacy":
        legacy = owned_legacy(state.activeSeat)
        if legacy is None:
            reject("This player does not own an active Legacy to keep.")
        legacy.history.append(LegacyChange(kind="retained", roundNumber=state.roundNumber, fromSeat=state.activeSeat, toSeat=state.activeSeat))
        state.designatedLegacyId = legacy.id
        payload.update(legacyId=legacy.id, text=legacy.subject, seat=state.activeSeat)
        select_exploration()
    elif command.action == "preserve_legacy" and state.step == "preserve_legacy":
        legacy = next((item for item in state.legacyRecords if item.id == str(command.legacyId) and item.id == state.pendingLegacyId and item.status == "retired"), None)
        seat = command.seat
        if legacy is None or seat is None or seat > players or seat == state.pendingLegacyOwnerSeat:
            reject("Another player may preserve the pending discarded Legacy by replacing their own.")
        previous = owned_legacy(seat)
        from_seat = state.pendingLegacyOwnerSeat
        state.pendingLegacyId = None
        state.pendingLegacyOwnerSeat = None
        if previous:
            retire(previous)
        legacy.status, legacy.ownerSeat = "active", seat
        legacy.history.append(LegacyChange(kind="preserved", roundNumber=state.roundNumber, fromSeat=from_seat, toSeat=seat))
        payload.update(legacyId=legacy.id, seat=seat, text=legacy.subject)
        if previous is None:
            select_exploration()
    elif command.action == "finish_replacement" and state.step == "preserve_legacy":
        select_exploration()
    elif command.action == "assign_legacy" and state.step not in {"setup", "complete"}:
        legacy = next((item for item in state.legacyRecords if item.id == str(command.legacyId) and item.status == "unassigned"), None)
        if legacy is None or command.seat is None or command.seat > players or owned_legacy(command.seat):
            reject("Assign an imported Legacy to an original player who does not already own one.")
        if any(item.status == "active" and item.subject.casefold() == legacy.subject.casefold() for item in state.legacyRecords):
            reject("That subject already has an active Legacy. Leave the imported copy unassigned.")
        legacy.status, legacy.ownerSeat = "active", command.seat
        legacy.history.append(LegacyChange(kind="assigned", roundNumber=state.roundNumber, toSeat=command.seat))
        payload.update(legacyId=legacy.id, seat=command.seat, text=legacy.subject)
    elif command.action == "select_legacy" and state.step == "select_legacy":
        legacy = next((item for item in state.legacyRecords if item.id == str(command.legacyId) and item.status == "active"), None)
        if legacy is None:
            reject("Choose any active Legacy to explore, regardless of its owner.")
        state.explorationLegacyId, state.legacy = legacy.id, legacy.subject
        payload.update(legacyId=legacy.id, text=legacy.subject)
        baseline = state.existingCardIds
        enter("explore_legacy", state.activeSeat)
        if state.legacyResumeBaseline:
            state.existingCardIds = baseline
            state.legacyResumeBaseline = False
    elif command.action == "advance" and state.step in CONTRIBUTION_STEPS:
        ids = payload["cardIds"]
        maximum = 2 if state.step in {"lens_creates", "lens_finishes"} else 1
        if not 1 <= len(ids) <= maximum or len(set(ids)) != len(ids):
            reject("Select one contribution card (or two nested cards on either Lens turn).")
        if any(id not in card_map for id in ids):
            reject("Every contribution must belong to this history.")
        if any(id in state.existingCardIds or id in state.usedCardIds for id in ids):
            reject("Choose cards created during this turn and not used by an earlier contribution.")
        if len(ids) == 2 and not (card_map[ids[0]].parent_id == ids[1] or card_map[ids[1]].parent_id == ids[0]):
            reject("The Lens turn's two cards must be directly nested: Period + Event or Event + Scene.")
        if state.step == "explore_legacy" and card_map[ids[0]].type not in {"Event", "Scene"}:
            reject("Explore a Legacy with an Event or Scene.")
        for id in ids:
            if card_map[id].type == "Scene":
                scene = state.scenes.get(id)
                if scene is None or scene.phase != "complete":
                    reject("Complete the Scene's Question, answer/moot result, and Tone before accepting its contribution.")
                if state.step == "explore_legacy" and scene.mode != "dictated":
                    reject("Legacy exploration accepts Events or completed dictated Scenes only.")
        state.usedCardIds.extend(ids)
        if state.step != "explore_legacy":
            state.roundCardIds.extend(ids)
        else:
            payload["legacyId"] = state.explorationLegacyId
        if state.step == "lens_creates":
            state.tableIndex = 0
            enter("table_creates", others[0])
        elif state.step == "table_creates":
            state.tableIndex += 1
            if state.tableIndex < len(others):
                enter("table_creates", others[state.tableIndex])
            else:
                enter("lens_finishes", state.lensSeat)
        elif state.step == "lens_finishes":
            enter("choose_legacy", (state.lensSeat - 2) % players + 1)
        else:
            state.roundNumber += 1
            state.lensSeat = state.lensSeat % players + 1
            state.focus = ""
            state.legacy = ""
            state.roundCardIds = []
            state.designatedLegacyId = None
            state.explorationLegacyId = None
            if state.stopAfterRound:
                state.sessionStatus = "paused"
                state.stopAfterRound = False
            enter("declare_focus", state.lensSeat)
    elif command.action == "finish" and state.step == "declare_focus":
        enter("complete", state.lensSeat)
    else:
        reject("That action is not allowed at the current step.")

    # Compatibility summary only; structured records own lifecycle and identity.
    state.legacies = [item.subject for item in state.legacyRecords if item.status == "active"]
    revision = flow.revision + 1
    if command.action == "advance" or command.action == "first_pass":
        payload["contributionId"] = accept_contribution(game_id, revision, before, state, payload["cardIds"], card_map, session,
            seat=command.seat if command.action == "first_pass" else None)
    if command.action == "undo":
        contribution = session.scalar(select(ContributionModel).where(ContributionModel.game_id == str(game_id), ContributionModel.action_revision == payload["targetRevision"]))
        if contribution:
            contribution.withdrawn_at_revision = revision
    result = session.execute(update(FlowModel).where(FlowModel.game_id == str(game_id), FlowModel.revision == command.expectedRevision).values(state=state.model_dump(), revision=revision))
    if result.rowcount != 1:
        session.rollback()
        raise HTTPException(409, "Game flow changed. Reload the flow before trying again.")
    session.add(FlowActionModel(game_id=str(game_id), revision=revision, kind=command.action, payload=payload, before=before.model_dump(), after=state.model_dump()))
    game.status = "setup" if state.step == "setup" else "complete" if state.step == "complete" else "active"
    game.updated_at = utc_now()
    session.commit()
    session.expire_all()
    return response_for(game_id, session)
