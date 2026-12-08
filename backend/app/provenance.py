"""Immutable content versions and accepted contribution snapshots."""
from uuid import uuid4
from sqlalchemy import select, func
from app.models import CardRevisionModel, ContributionModel, FlowActionModel
from app.schemas import CardResponse


def content_for(card, scene=None):
    content = {field: getattr(card, field) for field in ("title", "summary", "body", "notes", "tone", "type")}
    content["parentId"] = card.parent_id
    if scene is not None:
        content["scene"] = scene.model_dump()
    return content


def version_for(card, session):
    value = session.scalar(select(func.max(CardRevisionModel.version)).where(CardRevisionModel.card_id == card.id))
    return value if value is not None else 0


def ensure_baseline(card, session):
    exists = session.scalar(select(CardRevisionModel.id).where(CardRevisionModel.card_id == card.id).limit(1))
    if exists is None:
        session.add(CardRevisionModel(game_id=card.game_id, card_id=card.id, version=0, step="imported",
            content=content_for(card), reason="Existing saved card; original author and creation turn were not recorded."))
        session.flush()


def record_version(card, state, session, reason="", actor=None, scene=None, new=False):
    if not new:
        ensure_baseline(card, session)
    revision = CardRevisionModel(game_id=card.game_id, card_id=card.id,
        version=1 if new else version_for(card, session) + 1,
        actor_seat=actor if actor is not None else (state.activeSeat if state.step != "setup" else None),
        round_number=state.roundNumber, step=state.step, reason=reason, content=content_for(card, scene))
    session.add(revision)
    session.flush()
    return revision


def was_accepted(card, session):
    records = session.scalars(select(ContributionModel).where(ContributionModel.game_id == card.game_id))
    if any(any(snapshot["id"] == card.id for snapshot in record.snapshots) for record in records):
        return True
    return any(card.id in action.payload.get("cardIds", []) for action in session.scalars(select(FlowActionModel).where(
        FlowActionModel.game_id == card.game_id, FlowActionModel.kind.in_(["advance", "first_pass"]))))


def card_response(card, session):
    response = CardResponse.model_validate(card)
    versions = list(session.scalars(select(CardRevisionModel).where(CardRevisionModel.card_id == card.id).order_by(CardRevisionModel.version)))
    response.revision = versions[-1].version if versions else 0
    if versions:
        response.creatorSeat = versions[0].actor_seat
        response.creationRound = versions[0].round_number
        response.creationStep = versions[0].step
    response.accepted = was_accepted(card, session)
    return response


def accept_contribution(game_id, revision, before, state, ids, cards, session, seat=None):
    snapshots = []
    for id in ids:
        card = cards[id]
        ensure_baseline(card, session)
        scene = state.scenes.get(id)
        snapshots.append({"id": id, "version": version_for(card, session), "position": card.position, "sessionNumber":before.sessionNumber,
            "content": content_for(card, scene), "legacySubject":before.legacy if before.step == "explore_legacy" else None})
    record = ContributionModel(id=str(uuid4()), game_id=str(game_id), action_revision=revision,
        seat=seat or before.activeSeat, round_number=before.roundNumber, step=before.step,
        focus=before.focus if before.step != "explore_legacy" else "",
        legacy_id=before.explorationLegacyId if before.step == "explore_legacy" else None, snapshots=snapshots)
    session.add(record)
    return record.id


def contribution_response(record):
    return {"id": record.id, "actionRevision": record.action_revision, "seat": record.seat,
        "roundNumber": record.round_number, "step": record.step, "focus": record.focus,
        "legacyId": record.legacy_id, "snapshots": record.snapshots,
        "legacySubject": record.snapshots[0].get("legacySubject") if record.snapshots else None,
        "sessionNumber": record.snapshots[0].get("sessionNumber") if record.snapshots else None,
        "withdrawnAtRevision": record.withdrawn_at_revision, "createdAt": record.created_at.isoformat()}
