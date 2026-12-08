"""Scene substates share the game's revision lock and append-only action log."""
from uuid import uuid4
from app.schemas import SceneState, SceneCast, SceneEntry, PushState
from app.provenance import record_version, ensure_baseline


def apply_scene(state, command, cards, players, session, reject):
    cmd = command.scene
    if cmd is None or cmd.seat > players:
        reject("Choose an original player and a Scene action.")
    id = str(cmd.cardId)
    card = cards.get(id)
    if card is None or card.type != "Scene":
        reject("Choose a Scene belonging to this history.")
    if state.activeSceneId and state.activeSceneId != id:
        reject("Complete the active Scene before starting or changing another Scene.")
    scene = state.scenes.get(id)
    text = cmd.text.strip()

    def need(condition, message):
        if not condition:
            reject(message)

    def entry(kind, text, target=None):
        return SceneEntry(id=str(uuid4()), seat=cmd.seat, kind=kind, text=text, targetSeat=target, perception=cmd.perception.strip())

    def winning_proposal(push):
        highest=max(push.totals.values())
        tied=[proposal for proposal in push.proposals if push.totals[proposal["id"]]==highest]
        return min(tied,key=lambda proposal:scene.order.index(proposal["seat"]))

    if cmd.kind == "begin":
        need(scene is None, "This Scene already has a lifecycle.")
        need(state.step in {"lens_creates", "table_creates", "lens_finishes", "explore_legacy"}, "Scenes begin during a contribution turn.")
        need(cmd.seat == state.activeSeat, "Only the active creating player can set up this Scene.")
        need(id not in state.existingCardIds and id not in state.usedCardIds, "Begin a new, unused Scene from this turn.")
        need(state.step != "explore_legacy" or cmd.mode == "dictated", "Legacy exploration allows dictated Scenes only.")
        need(cmd.question.strip() and cmd.setting.strip() and cmd.reviewedRules, "State an unanswered Question and setting, and review established facts and character restrictions with the table.")
        required = [value.strip() for value in cmd.requiredCharacters]
        banned = [value.strip() for value in cmd.bannedCharacters]
        need(all(required + banned) and len(set(s.casefold() for s in required)) == len(required)
            and len(set(s.casefold() for s in banned)) == len(banned), "Use distinct, nonblank character restrictions.")
        need(not set(s.casefold() for s in required) & set(s.casefold() for s in banned), "A required character cannot also be banned.")
        need('time' not in [value.casefold() for value in required], "Require a specific force or group, not generic Time.")
        need(cmd.mode == "played" or not (required or banned), "Dictated Scenes skip cast restrictions and character selection.")
        ensure_baseline(card, session)
        scene = SceneState(cardId=id, mode=cmd.mode, phase="cast" if cmd.mode == "played" else "dictation",
            creatorSeat=cmd.seat, roundNumber=state.roundNumber, creationStep=state.step, creationSession=state.sessionNumber,
            question=cmd.question.strip(), setting=cmd.setting.strip(), requiredCharacters=required,
            bannedCharacters=banned, order=[(cmd.seat-offset-1) % players+1 for offset in range(1, players+1)])
        state.scenes[id] = scene
        state.activeSceneId = id
        return

    need(scene is not None, "Begin the Scene before recording its lifecycle.")
    if cmd.kind == "correct":
        need(scene.phase == "complete" and not state.activeSceneId, "Only a completed Scene can receive an explicit correction.")
        need(cmd.reason.strip() and cmd.reviewedRules, "Record the correction reason and review its effect on established fiction with the table.")
        need(cmd.question.strip() and cmd.setting.strip() and (text if cmd.moot else cmd.answer.strip()), "Keep the Question, setting, and answer or moot explanation explicit.")
        need(cmd.tone != "ambiguous", "A correction must record the final light/dark Tone.")
        scene.question, scene.setting = cmd.question.strip(), cmd.setting.strip()
        scene.moot, scene.answer, scene.mootReason = cmd.moot, "" if cmd.moot else cmd.answer.strip(), text if cmd.moot else ""
        scene.tone, card.tone = cmd.tone, cmd.tone
        scene.toneBasis = "Explicit table-reviewed correction"
        card.summary = scene.mootReason if scene.moot else scene.answer
        record_version(card, state, session, reason=cmd.reason.strip(), actor=cmd.seat, scene=scene)
        return

    need(state.activeSceneId == id and scene.phase != "complete", "This Scene is complete; use an explicit correction to change its result.")
    if cmd.kind == "revise_setup":
        need(scene.phase in {"dictation", "cast", "thoughts"} and cmd.seat == scene.creatorSeat, "The creator may correct setup only before narration/play.")
        need(cmd.question.strip() and cmd.setting.strip() and cmd.reason.strip() and cmd.reviewedRules, "Record the revised Question/setting, correction reason, and table review.")
        required=[value.strip() for value in cmd.requiredCharacters]
        banned=[value.strip() for value in cmd.bannedCharacters]
        need(all(required+banned) and len(set(value.casefold() for value in required))==len(required)
            and len(set(value.casefold() for value in banned))==len(banned)
            and not set(value.casefold() for value in required)&set(value.casefold() for value in banned), "Use distinct nonblank restrictions with no required/banned overlap.")
        need(scene.mode == "played" or not (required or banned), "Dictated Scenes skip cast restrictions.")
        need('time' not in [value.casefold() for value in required], "Require a specific force or group, not generic Time.")
        scene.setupHistory.append({"question":scene.question,"setting":scene.setting,"requiredCharacters":scene.requiredCharacters,
            "bannedCharacters":scene.bannedCharacters,"cast":[item.model_dump() for item in scene.cast],
            "thoughts":[item.model_dump() for item in scene.thoughts],"reason":cmd.reason.strip(),"seat":cmd.seat})
        scene.question,scene.setting=cmd.question.strip(),cmd.setting.strip()
        scene.requiredCharacters,scene.bannedCharacters=required,banned
        scene.cast,scene.thoughts=[],[]
        scene.phase="cast" if scene.mode=="played" else "dictation"
    elif cmd.kind == "dictate":
        need(scene.phase == "dictation" and cmd.seat == scene.creatorSeat, "Only the creator narrates a dictated Scene.")
        need(text and cmd.answer.strip(), "Record the narration and its answer to the Question.")
        scene.transcript.append(entry("dictation", text))
        scene.answer = cmd.answer.strip()
        scene.phase = "tone"
    elif cmd.kind == "cast":
        need(scene.phase == "cast" and cmd.seat == scene.order[len(scene.cast)], "Choose characters in rightward order, creator last.")
        need(cmd.character.strip() and cmd.reviewedRules, "Choose a character/force or background role and confirm the table reviewed the required/banned restrictions.")
        need(cmd.character.strip().casefold() not in [name.casefold() for name in scene.bannedCharacters], "That exact character is banned; the table also reviews category restrictions.")
        need(cmd.role != "time" or not any(item.role == "time" for item in scene.cast), "At most one player portrays Time.")
        need(cmd.role != "time" or cmd.character.strip().casefold()!='time', "Describe the specific force or group represented by Time.")
        if cmd.requiredCharacter is not None:
            need(cmd.role != "background" and cmd.requiredCharacter in scene.requiredCharacters
                and not any(item.requiredCharacter == cmd.requiredCharacter for item in scene.cast), "Assign an unfilled required character/category to a participating character or force.")
        chosen = SceneCast(seat=cmd.seat, character=cmd.character.strip(), role=cmd.role, requiredCharacter=cmd.requiredCharacter)
        filled = {item.requiredCharacter for item in scene.cast} | {chosen.requiredCharacter}
        need(len(set(scene.requiredCharacters)-filled) <= players-len(scene.cast)-1,
            "Assign a required character/category now so the remaining players can fill every required role.")
        scene.cast.append(chosen)
        if len(scene.cast) == players:
            scene.phase = "thoughts"
    elif cmd.kind == "thought":
        need(scene.phase == "thoughts" and cmd.seat == scene.order[len(scene.thoughts)], "Reveal opening thoughts in the same rightward order.")
        member = next(item for item in scene.cast if item.seat == cmd.seat)
        need(text, "Every character, including a background character, reveals a thought without definitively answering the Question.")
        scene.thoughts.append(entry("thought", text))
        if len(scene.thoughts) == players:
            scene.phase = "play"
    elif cmd.kind == "narrate":
        need(scene.phase == "play" and text, "Narration is available during Scene play.")
        member = next(item for item in scene.cast if item.seat == cmd.seat)
        if cmd.entryKind in {"character_action","character_fate"}:
            need(cmd.targetSeat is None or cmd.targetSeat == cmd.seat, "A player controls their own character/Time force, not another player's choices or reactions.")
        else:
            need(cmd.targetSeat is None, "World/secondary narration cannot claim another player's main-character authority.")
        if cmd.entryKind == "world":
            need(cmd.perception.strip(), "Explain how your character perceives/knows this fact and include their reaction. Unseen facts require a proactive Push; unsupported claims remain belief/hearsay.")
        scene.transcript.append(entry(cmd.entryKind, text, cmd.seat if cmd.entryKind in {"character_action","character_fate"} else None))
    elif cmd.kind == "start_push":
        need(scene.phase == "play" and scene.mode == "played", "Push is available only during played Scene play.")
        need(text and cmd.reviewedRules, "State a fixed proposal and review Push eligibility with the table.")
        target=None
        if cmd.targetId:
            need(scene.transcript, "There is no immediate narration to replace.")
            target=scene.transcript[-1]
            need(target.id == str(cmd.targetId) and target.kind in {"world", "secondary","character_fate"}, "Push targets immediate world/secondary narration or what happens to a character, never their choices or reactions.")
            need(cmd.seat != target.seat and text != target.text, "Another player proposes an alternative; the original speaker's proposal is already fixed.")
        else:
            need(cmd.pushScope in {"secondary","character_perception","character_fate","unseen"} or cmd.changesKnowledge or cmd.unseenFact,
                "Classify a proactive Push as perception, character fate, secondary-character material, an unseen fact, or a declared knowledge revision.")
            need(cmd.targetSeat is None or cmd.targetSeat <= players, "Identify an original player for a character-specific Push.")
        need(all(1 <= seat <= players for seat in cmd.affectedSeats) and len(set(cmd.affectedSeats)) == len(cmd.affectedSeats), "Identify original players affected by a knowledge change.")
        need(not cmd.changesKnowledge or cmd.affectedSeats, "Identify whose established knowledge would materially change.")
        proposals=[{"id":str(uuid4()),"seat":cmd.seat,"text":text}]
        if target:proposals.insert(0,{"id":str(uuid4()),"seat":target.seat,"text":target.text})
        scene.push = PushState(targetId=target.id if target else None, proposals=proposals,scope=target.kind if target else cmd.pushScope,
            unseenFact=cmd.unseenFact or cmd.pushScope=="unseen", changesKnowledge=cmd.changesKnowledge, affectedSeats=cmd.affectedSeats if cmd.changesKnowledge else [])
        scene.phase = "push_proposals"
    elif cmd.kind == "propose":
        need(scene.phase == "push_proposals" and text, "Alternatives can be added before voting; stated proposals cannot be edited.")
        need(all(p["text"] != text for p in scene.push.proposals), "That proposal is already recorded.")
        need(len(scene.push.proposals)<players and all(p["seat"] != cmd.seat for p in scene.push.proposals), "Each player has at most one fixed proposal, including the original narration.")
        scene.push.proposals.append({"id":str(uuid4()),"seat":cmd.seat,"text":text})
    elif cmd.kind == "consent_push":
        need(scene.phase in {"push_proposals", "push_votes", "push_resolve"} and cmd.seat in scene.push.affectedSeats, "Only an affected player records consent to materially change their character's established knowledge.")
        # Backward-compatible acknowledgement only: p.46 uses the Push vote,
        # not a separate unilateral veto by an affected character's player.
        if cmd.agree and cmd.seat not in scene.push.knowledgeConsents:
            scene.push.knowledgeConsents.append(cmd.seat)
    elif cmd.kind == "open_vote":
        need(scene.phase == "push_proposals" and cmd.reviewedRules, "Confirm the table has finished proposing alternatives before freezing proposals for simultaneous voting.")
        if len(scene.push.proposals)==1:
            scene.push.totals={scene.push.proposals[0]["id"]:0}
            scene.push.winnerId=scene.push.proposals[0]["id"]
            scene.phase="push_resolve"
        else:scene.phase = "push_votes"
    elif cmd.kind == "vote":
        need(scene.phase == "push_votes" and cmd.seat not in scene.push.votedSeats, "Each player submits one sealed ballot per Push.")
        ids = [support.proposalId for support in cmd.supports]
        need(len(set(ids)) == len(ids) and all(id in [p["id"] for p in scene.push.proposals] for id in ids), "Support up to two different proposals, each with strength 1–5, or abstain.")
        scene.push.votes.append({"seat":cmd.seat,"supports":[support.model_dump() for support in cmd.supports],"rock":not cmd.supports})
        scene.push.votedSeats.append(cmd.seat)
        if len(scene.push.votedSeats) == players:
            scene.push.totals = {p["id"]:sum(s["strength"] for ballot in scene.push.votes for s in ballot["supports"] if s["proposalId"] == p["id"]) for p in scene.push.proposals}
            scene.phase = "push_resolve"
            scene.push.winnerId=winning_proposal(scene.push)["id"]
    elif cmd.kind == "resolve_push":
        need(scene.phase == "push_resolve", "Reveal all ballots before resolving the Push.")
        result=winning_proposal(scene.push)
        need(cmd.proposalId is None or str(cmd.proposalId)==result["id"], "The highest total wins; ties go to the proposer earliest in Scene setup order.")
        need(cmd.seat==result["seat"], "The winning proposer chooses how to enact the result: Narrate or Play.")
        need(cmd.resolutionMode != "narrate" or text, "The winner narrates how their winning proposal happens or is perceived.")
        scene.push.winnerId, scene.push.ruling = result["id"], "No counterproposal" if len(scene.push.proposals)==1 else "Highest support; ties resolved by Scene setup order"
        scene.push.enactmentMode=cmd.resolutionMode
        scene.transcript.append(entry("push_result", result["text"]+("\n"+text if cmd.resolutionMode=="narrate" else "")))
        scene.pushes.append(scene.push)
        scene.push = None
        scene.phase = "play"
    elif cmd.kind == "request_close":
        need(scene.phase == "play", "Finish any active Push before proposing Scene closure.")
        need(cmd.answer.strip() if not cmd.moot else text, "Record the answer, or explain why the Question is moot.")
        scene.answer, scene.moot, scene.mootReason = cmd.answer.strip() if not cmd.moot else "", cmd.moot, text if cmd.moot else ""
        scene.closureConfirmations = [cmd.seat]
        scene.phase = "closure"
    elif cmd.kind == "confirm_close":
        need(scene.phase == "closure", "There is no pending answer/moot result to review.")
        if not cmd.agree:
            scene.answer, scene.moot, scene.mootReason = "", False, ""
            scene.closureConfirmations = []
            scene.phase = "play"
        elif cmd.seat not in scene.closureConfirmations:
            scene.closureConfirmations.append(cmd.seat)
            if len(scene.closureConfirmations) == players:
                scene.phase = "tone"
    elif cmd.kind == "tone":
        need(scene.phase == "tone", "Discuss Tone after the Question is answered or agreed moot.")
        scene.toneViews[str(cmd.seat)] = cmd.tone
    elif cmd.kind == "complete":
        need(scene.phase == "tone" and len(scene.toneViews) == players, "Record every original player's Tone view before finalizing the Scene.")
        views = set(scene.toneViews.values())
        parent = cards[card.parent_id]
        need(cmd.tableTone is None or cmd.reviewedRules, "Confirm the table's final Tone decision after discussion.")
        need(cmd.tableTone is not None or len(views)==1, "Conflicting initial views are not an ambiguous Scene. Record the table's final light/dark or explicitly ambiguous decision.")
        decision=cmd.tableTone or next(iter(views))
        scene.tone = decision if decision != "ambiguous" else ("dark" if parent.tone == "light" else "light")
        scene.toneBasis = "Table agreement" if decision != "ambiguous" else "Ambiguous Tone: opposite of enclosing Event"
        scene.phase = "complete"
        card.tone, card.summary = scene.tone, scene.mootReason if scene.moot else scene.answer
        record_version(card, state, session, reason="Completed Scene", actor=scene.creatorSeat, scene=scene)
        state.activeSceneId = None
    else:
        reject("That Scene action is not allowed in the current phase.")
