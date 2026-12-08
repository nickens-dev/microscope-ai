"""Scene authority, closure, provenance, and session acceptance gates."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import select, func, delete
from sqlalchemy.orm import Session
from app.flow import get_flow, apply_flow_action
from app.main import create_game, create_card, update_card, list_cards, list_contributions, card_versions, delete_game
from app.models import GameModel, CardModel, FlowModel, CardRevisionModel, ContributionModel
from app.schemas import CreateGameInput, CreateCardInput, UpdateCardInput, FlowCommand
from test_cards import GameFixture
import test_flow


class SceneSessionTests(GameFixture):
    command=test_flow.FlowTests.command
    prepare=test_flow.FlowTests.prepare
    start=test_flow.FlowTests.start
    contribute=test_flow.FlowTests.contribute

    def reject(self, operation, code=422):
        with self.assertRaises(HTTPException) as error:
            operation()
        self.assertEqual(error.exception.status_code,code)

    def scene(self, session, kind, id, seat=1, **data):
        return self.command(session,"scene",scene=dict(kind=kind,cardId=str(id),seat=seat,**data))

    def begin(self, session, mode="dictated", players=2, **data):
        if players != 2:
            self.game=create_game(CreateGameInput(title="Scenes",bigPicture="A history",players=[{"name":str(s),"controller":"human"} for s in range(1,players+1)]),session)
        self.start(session)
        self.command(session,"set_focus",text="A discovery")
        parent=next(c.id for c in list_cards(self.game.id,session) if c.type=="Period")
        event=self.create(session,"Event",parent)
        card=self.create(session,"Scene",event.id)
        self.scene(session,"begin",card.id,mode=mode,question="Who sealed the archive?",setting="Inside the observatory",reviewedRules=True,**data)
        return event,card

    def tone_and_complete(self, session, card, tone="ambiguous"):
        count=len(session.get(GameModel,str(self.game.id)).players)
        for seat in range(1,count+1):
            self.scene(session,"tone",card.id,seat=seat,tone=tone)
        return self.scene(session,"complete",card.id)

    def dictate(self, session, card):
        self.scene(session,"dictate",card.id,text="The keeper seals the archive.",answer="The keeper.")
        return self.tone_and_complete(session,card)

    def play(self, session, card):
        order=get_flow(self.game.id,session).state.scenes[str(card.id)].order
        for seat in order:
            self.scene(session,"cast",card.id,seat=seat,character=f"Character {seat}",reviewedRules=True)
        for seat in order:
            self.scene(session,"thought",card.id,seat=seat,text="I wonder what is hidden.")

    def test_dictated_requires_creator_narration_answer_and_table_tone(self):
        with Session(self.engine) as session:
            event,card=self.begin(session)
            self.reject(lambda:self.command(session,"advance",cardIds=[event.id]))
            self.reject(lambda:self.scene(session,"dictate",card.id,seat=2,text="Narration",answer="Answer"))
            self.reject(lambda:self.scene(session,"dictate",card.id,text="Narration",answer=" "))
            self.scene(session,"dictate",card.id,text="The keeper seals it.",answer="The keeper.")
            self.reject(lambda:self.scene(session,"complete",card.id))
            self.scene(session,"tone",card.id,seat=1,tone="ambiguous")
            self.reject(lambda:self.scene(session,"complete",card.id))
            self.scene(session,"tone",card.id,seat=2,tone="light")
            self.reject(lambda:self.scene(session,"complete",card.id))
            completed=self.scene(session,"complete",card.id,tableTone="ambiguous",reviewedRules=True)
            state=completed.state.scenes[str(card.id)]
            self.assertEqual((state.phase,state.tone),("complete","dark"))
            self.assertIsNone(completed.state.activeSceneId)
            flow=self.command(session,"advance",cardIds=[event.id,card.id])
            self.assertEqual(flow.state.step,"table_creates")
            snapshot=list_contributions(self.game.id,session)[-1]["snapshots"][1]
            self.assertEqual(snapshot["content"]["scene"]["answer"],"The keeper.")
            self.assertEqual(snapshot["version"],2)

    def test_generic_scene_cannot_be_accepted_without_lifecycle(self):
        with Session(self.engine) as session:
            self.start(session);self.command(session,"set_focus",text="Focus")
            parent=next(c.id for c in list_cards(self.game.id,session) if c.type=="Period")
            event=self.create(session,"Event",parent);card=self.create(session,"Scene",event.id)
            self.reject(lambda:self.command(session,"advance",cardIds=[card.id]))
            self.reject(lambda:self.scene(session,"begin",card.id,question="",setting="Here",reviewedRules=True))

    def test_cast_and_thought_order_for_two_to_five_players(self):
        for count in range(2,6):
            with self.subTest(players=count),Session(self.engine) as session:
                _,card=self.begin(session,"played",players=count)
                state=get_flow(self.game.id,session).state.scenes[str(card.id)]
                self.assertEqual(state.order,list(range(count,0,-1)))
                self.reject(lambda:self.scene(session,"cast",card.id,seat=1,character="Creator",reviewedRules=True))
                self.play(session,card)
                state=get_flow(self.game.id,session).state.scenes[str(card.id)]
                self.assertEqual((state.phase,[c.seat for c in state.cast]),("play",state.order))

    def test_required_banned_background_and_single_time_role(self):
        with Session(self.engine) as session:
            _,card=self.begin(session,"played",players=3,requiredCharacters=["The keeper"],bannedCharacters=["The emperor"])
            self.reject(lambda:self.scene(session,"cast",card.id,seat=3,character="The emperor",reviewedRules=True))
            self.scene(session,"cast",card.id,seat=3,character="The passing centuries",role="time",reviewedRules=True)
            self.reject(lambda:self.scene(session,"cast",card.id,seat=2,character="War",role="time",reviewedRules=True))
            self.scene(session,"cast",card.id,seat=2,character="Background",role="background",reviewedRules=True)
            self.reject(lambda:self.scene(session,"cast",card.id,seat=1,character="Observer",reviewedRules=True))
            self.scene(session,"cast",card.id,seat=1,character="The keeper",requiredCharacter="The keeper",reviewedRules=True)
            self.scene(session,"thought",card.id,seat=3,text="What will survive?")
            self.scene(session,"thought",card.id,seat=2,text="I hope to go unnoticed.")
            self.scene(session,"thought",card.id,seat=1,text="I must keep it safe.")
            self.scene(session,"narrate",card.id,seat=2,text="I step back quietly.",entryKind="character_action")

    def test_main_character_authority_and_played_closure(self):
        with Session(self.engine) as session:
            _,card=self.begin(session,"played")
            self.reject(lambda:self.scene(session,"narrate",card.id,text="Too soon"))
            self.play(session,card)
            self.reject(lambda:self.scene(session,"narrate",card.id,seat=1,text="They surrender",targetSeat=2))
            self.scene(session,"narrate",card.id,seat=1,text="I believe the archive is empty",entryKind="belief")
            self.scene(session,"request_close",card.id,answer="The keeper.")
            self.scene(session,"confirm_close",card.id,seat=2,agree=False)
            self.assertEqual(get_flow(self.game.id,session).state.scenes[str(card.id)].phase,"play")
            self.scene(session,"request_close",card.id,moot=True,text="The archive question no longer matters.")
            self.reject(lambda:self.scene(session,"tone",card.id,tone="light"))
            self.scene(session,"confirm_close",card.id,seat=2)
            flow=self.tone_and_complete(session,card,"dark")
            self.assertTrue(flow.state.scenes[str(card.id)].moot)
            self.assertEqual(flow.state.scenes[str(card.id)].transcript[0].kind,"belief")

    def push(self, session, card, knowledge=False):
        self.play(session,card)
        self.scene(session,"narrate",card.id,text="The door is locked.",entryKind="world",perception="My character perceives this and reacts.")
        target=get_flow(self.game.id,session).state.scenes[str(card.id)].transcript[-1].id
        return self.scene(session,"start_push",card.id,seat=2,targetId=target,text="The door is open.",reviewedRules=True,changesKnowledge=knowledge,affectedSeats=[1] if knowledge else [],unseenFact=True)

    def test_push_fixed_proposals_sealed_ballots_and_tie_ruling(self):
        with Session(self.engine) as session:
            _,card=self.begin(session,"played")
            flow=self.push(session,card)
            proposals=flow.state.scenes[str(card.id)].push.proposals
            self.scene(session,"open_vote",card.id,reviewedRules=True)
            self.reject(lambda:self.scene(session,"propose",card.id,text="A late alternative"))
            self.reject(lambda:self.scene(session,"vote",card.id,supports=[{"proposalId":proposals[0]["id"],"strength":1}]*2))
            flow=self.scene(session,"vote",card.id,supports=[{"proposalId":proposals[0]["id"],"strength":3}])
            self.assertEqual(flow.state.scenes[str(card.id)].push.votes,[])
            self.assertNotIn("supports",flow.recentActions[-1].payload["scene"])
            self.reject(lambda:self.scene(session,"vote",card.id))
            flow=self.scene(session,"vote",card.id,seat=2,supports=[{"proposalId":proposals[1]["id"],"strength":3}])
            self.assertEqual(len(flow.state.scenes[str(card.id)].push.votes),2)
            self.reject(lambda:self.scene(session,"resolve_push",card.id,proposalId=proposals[1]["id"]))
            flow=self.scene(session,"resolve_push",card.id,seat=2,proposalId=proposals[1]["id"])
            self.assertEqual(flow.state.scenes[str(card.id)].transcript[-1].text,"The door is open.")
            self.assertEqual(flow.state.scenes[str(card.id)].pushes[-1].winnerId,proposals[1]["id"])

    def test_push_knowledge_change_and_eligibility(self):
        with Session(self.engine) as session:
            _,card=self.begin(session,"played")
            self.play(session,card)
            flow=self.scene(session,"narrate",card.id,text="I leave.")
            target=flow.state.scenes[str(card.id)].transcript[-1].id
            self.reject(lambda:self.scene(session,"start_push",card.id,seat=2,targetId=target,text="You stay.",reviewedRules=True))
            self.scene(session,"narrate",card.id,text="The keeper always knew this.",entryKind="world",perception="My character perceives this and reacts.")
            target=get_flow(self.game.id,session).state.scenes[str(card.id)].transcript[-1].id
            flow=self.scene(session,"start_push",card.id,seat=2,targetId=target,text="The keeper had never heard this.",changesKnowledge=True,affectedSeats=[1],reviewedRules=True)
            proposal=flow.state.scenes[str(card.id)].push.proposals[1]["id"]
            self.scene(session,"open_vote",card.id,reviewedRules=True)
            for seat in [1,2]:self.scene(session,"vote",card.id,seat=seat,supports=[{"proposalId":proposal,"strength":5}])
            self.reject(lambda:self.scene(session,"resolve_push",card.id))
            flow=self.scene(session,"resolve_push",card.id,seat=2)
            self.assertEqual(flow.state.scenes[str(card.id)].phase,"play")

    def test_pause_resume_preserves_unfinished_scene_and_roster(self):
        with Session(self.engine) as session:
            _,card=self.begin(session,"played")
            self.scene(session,"cast",card.id,seat=2,character="Keeper",reviewedRules=True)
            before=get_flow(self.game.id,session).state.scenes[str(card.id)].model_dump()
            self.command(session,"pause")
            self.reject(lambda:self.scene(session,"cast",card.id,character="Observer",reviewedRules=True))
            self.reject(lambda:self.create(session))
        self.engine.dispose();self.engine=self.open_engine()
        with Session(self.engine) as session:
            loaded=get_flow(self.game.id,session)
            self.assertEqual(loaded.state.sessionStatus,"paused")
            self.assertEqual(loaded.state.scenes[str(card.id)].model_dump(),before)
            resumed=self.command(session,"resume")
            self.assertEqual(resumed.state.sessionNumber,2)
            self.assertEqual(resumed.state.scenes[str(card.id)].model_dump(),before)
            self.reject(lambda:self.command(session,"resume"))
            self.scene(session,"cast",card.id,character="Observer",reviewedRules=True)

    def test_legacy_accepts_completed_dictated_scene_only(self):
        with Session(self.engine) as session:
            self.start(session);self.command(session,"set_focus",text="Focus")
            _,period=self.contribute(session);self.contribute(session);self.contribute(session)
            flow=self.command(session,"set_legacy",text="The keeper",sourceCardIds=[str(period.id)])
            self.command(session,"select_legacy",legacyId=flow.state.designatedLegacyId)
            event=self.create(session,"Event",period.id);card=self.create(session,"Scene",event.id)
            self.reject(lambda:self.scene(session,"begin",card.id,seat=2,mode="played",question="Why?",setting="Here",reviewedRules=True))
            self.scene(session,"begin",card.id,seat=2,question="Why?",setting="Here",reviewedRules=True)
            self.scene(session,"dictate",card.id,seat=2,text="A reason emerges.",answer="To preserve the archive.")
            for seat in [1,2]:self.scene(session,"tone",card.id,seat=seat,tone="light")
            self.scene(session,"complete",card.id,seat=2)
            self.command(session,"advance",cardIds=[card.id])

    def test_contribution_versions_corrections_and_flow_only_undo(self):
        with Session(self.engine) as session:
            self.start(session);self.command(session,"set_focus",text="Focus")
            card=self.create(session)
            self.reject(lambda:self.command(session,"advance",cardIds=[card.id],cardVersions={str(card.id):0}),409)
            self.command(session,"advance",cardIds=[card.id])
            accepted=list_contributions(self.game.id,session)[-1]
            self.assertEqual((accepted["seat"],accepted["focus"],accepted["snapshots"][0]["version"]),(1,"Focus",1))
            self.reject(lambda:update_card(self.game.id,card.id,UpdateCardInput(title="Correction",expectedRevision=1),session))
            changed=update_card(self.game.id,card.id,UpdateCardInput(title="Correction",expectedRevision=1,correctionReason="Clarify the recorded description"),session)
            self.assertEqual(changed.revision,2)
            self.reject(lambda:update_card(self.game.id,card.id,UpdateCardInput(title="Stale",expectedRevision=1,correctionReason="Reason"),session),409)
            undo=self.command(session,"undo")
            withdrawn=list_contributions(self.game.id,session)[-1]
            self.assertEqual(withdrawn["withdrawnAtRevision"],undo.revision)
            self.assertEqual(withdrawn["snapshots"],accepted["snapshots"])
            self.assertEqual(session.get(CardModel,str(card.id)).title,"Correction")
            self.assertEqual(len(card_versions(self.game.id,card.id,session)),2)
            self.command(session,"advance",cardIds=[card.id])
            self.assertEqual(list_contributions(self.game.id,session)[-1]["snapshots"][0]["version"],2)

    def test_completed_scene_corrections_preserve_original_acceptance(self):
        with Session(self.engine) as session:
            event,card=self.begin(session)
            self.dictate(session,card)
            self.command(session,"advance",cardIds=[event.id,card.id])
            original=list_contributions(self.game.id,session)[-1]
            self.reject(lambda:update_card(self.game.id,card.id,UpdateCardInput(title="Scene",summary="Silent retcon",expectedRevision=2,correctionReason="Change"),session))
            self.scene(session,"correct",card.id,seat=2,question="Who sealed it?",setting="The observatory",answer="The apprentice keeper.",tone="dark",reason="The table corrects the mistaken attribution.",reviewedRules=True)
            self.command(session,"undo")
            state=get_flow(self.game.id,session).state.scenes[str(card.id)]
            self.assertEqual(state.answer,"The apprentice keeper.")
            saved=list_contributions(self.game.id,session)[-1]
            self.assertEqual(saved["snapshots"],original["snapshots"])
            self.assertEqual(saved["snapshots"][1]["content"]["scene"]["answer"],"The keeper.")

    def test_planned_last_focus_pauses_between_rounds_not_history_finish(self):
        with Session(self.engine) as session:
            self.start(session);self.command(session,"set_focus",text="Last Focus of session")
            self.command(session,"plan_pause",stopAfterRound=True)
            _,period=self.contribute(session);self.contribute(session);self.contribute(session)
            flow=self.command(session,"set_legacy",text="The keeper",sourceCardIds=[str(period.id)])
            self.command(session,"select_legacy",legacyId=flow.state.designatedLegacyId)
            flow,_=self.contribute(session,"Event",period.id)
            self.assertEqual((flow.state.step,flow.state.roundNumber,flow.state.sessionStatus),("declare_focus",2,"paused"))
            self.assertEqual(session.get(GameModel,str(self.game.id)).status,"active")
            self.reject(lambda:self.command(session,"set_focus",text="Premature"))
            self.command(session,"resume")
            undo=self.command(session,"undo")
            self.assertEqual((undo.state.step,undo.state.sessionStatus,undo.state.sessionNumber),("explore_legacy","running",2))

    def test_concurrent_resume_commits_once(self):
        with Session(self.engine) as session:
            self.start(session);paused=self.command(session,"pause")
        barrier=Barrier(2)
        def resume(_):
            with Session(self.engine) as session:
                barrier.wait(timeout=5)
                try:return apply_flow_action(self.game.id,FlowCommand(action="resume",expectedRevision=paused.revision),session).revision
                except HTTPException as error:return error.status_code
        with ThreadPoolExecutor(max_workers=2) as workers:results=list(workers.map(resume,range(2)))
        self.assertEqual(sorted(results),sorted([paused.revision+1,409]))

    def test_history_deletion_removes_versions_and_contributions(self):
        with Session(self.engine) as session:
            self.start(session)
            self.assertGreater(session.scalar(select(func.count()).select_from(ContributionModel)),0)
            delete_game(self.game.id,session)
            self.assertEqual(session.scalar(select(func.count()).select_from(ContributionModel)),0)
            self.assertEqual(session.scalar(select(func.count()).select_from(CardRevisionModel)),0)

    def test_imported_accepted_card_has_honest_baseline_and_requires_correction(self):
        with Session(self.engine) as session:
            self.start(session);self.command(session,"set_focus",text="Focus")
            card=self.create(session);self.command(session,"advance",cardIds=[card.id])
            session.execute(delete(ContributionModel).where(ContributionModel.game_id==str(self.game.id)))
            session.execute(delete(CardRevisionModel).where(CardRevisionModel.card_id==str(card.id)))
            session.commit();session.expire_all()
            imported=next(c for c in list_cards(self.game.id,session) if c.id==card.id)
            self.assertEqual((imported.revision,imported.creatorSeat,imported.accepted),(0,None,True))
            self.reject(lambda:update_card(self.game.id,card.id,UpdateCardInput(title="Correction",expectedRevision=0),session))
            update_card(self.game.id,card.id,UpdateCardInput(title="Correction",expectedRevision=0,correctionReason="Correct imported text"),session)
            history=card_versions(self.game.id,card.id,session)
            self.assertEqual([item["version"] for item in history],[0,1])
            self.assertEqual(history[0]["content"]["title"],"Card")
            self.assertIsNone(history[0]["actorSeat"])
            self.assertEqual(list_contributions(self.game.id,session),[])

    def test_moot_scene_correction_can_record_a_reviewed_answer(self):
        with Session(self.engine) as session:
            _,card=self.begin(session,"played");self.play(session,card)
            self.scene(session,"request_close",card.id,moot=True,text="The table cannot answer this Question.")
            self.scene(session,"confirm_close",card.id,seat=2)
            self.tone_and_complete(session,card)
            flow=self.scene(session,"correct",card.id,question="Who sealed it?",setting="The archive",answer="The keeper.",tone="light",reason="The table corrects the incomplete result.",reviewedRules=True)
            self.assertFalse(flow.state.scenes[str(card.id)].moot)
            self.assertEqual(flow.state.scenes[str(card.id)].answer,"The keeper.")

    def test_knowledge_acknowledgement_is_not_a_veto_and_ballots_stay_hidden(self):
        with Session(self.engine) as session:
            _,card=self.begin(session,"played");flow=self.push(session,card,knowledge=True)
            proposal=flow.state.scenes[str(card.id)].push.proposals[1]["id"]
            self.scene(session,"open_vote",card.id,reviewedRules=True)
            self.scene(session,"vote",card.id,seat=2,supports=[{"proposalId":proposal,"strength":5}])
            flow=self.scene(session,"consent_push",card.id,agree=False)
            self.assertEqual(flow.state.scenes[str(card.id)].phase,"push_votes")
            self.assertEqual(flow.state.scenes[str(card.id)].push.votes,[])
            votes=[item for item in flow.recentActions if item.kind=="scene" and item.payload["scene"].get("kind")=="vote"]
            self.assertNotIn("supports",votes[-1].payload["scene"])

    def test_required_assignments_cannot_deadlock_cast_and_setup_corrections_are_explicit(self):
        with Session(self.engine) as session:
            _,card=self.begin(session,"played",requiredCharacters=["Keeper","Visitor"])
            self.reject(lambda:self.scene(session,"cast",card.id,seat=2,character="Someone else",reviewedRules=True))
            self.scene(session,"cast",card.id,seat=2,character="The keeper",requiredCharacter="Keeper",reviewedRules=True)
            self.scene(session,"revise_setup",card.id,question="Who opens the archive?",setting="The archive",requiredCharacters=["Keeper"],reason="The table clarifies the Question.",reviewedRules=True)
            scene=get_flow(self.game.id,session).state.scenes[str(card.id)]
            self.assertEqual((scene.phase,len(scene.cast),len(scene.setupHistory)),("cast",0,1))
            self.assertEqual(scene.setupHistory[0]["cast"][0]["character"],"The keeper")
