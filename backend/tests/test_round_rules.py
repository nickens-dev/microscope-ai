"""Acceptance coverage for Lens closing and owned Legacy lifecycles."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.flow import get_flow, apply_flow_action
from app.main import create_game, create_card, list_cards
from app.models import FlowModel, GameModel
from app.schemas import CreateGameInput, CreateCardInput, FlowCommand
from test_cards import GameFixture
import test_flow


class RoundRuleTests(GameFixture):
    command = test_flow.FlowTests.command
    prepare = test_flow.FlowTests.prepare
    start = test_flow.FlowTests.start
    contribute = test_flow.FlowTests.contribute

    def complete_scene(self, session, card):
        state=get_flow(self.game.id,session).state
        self.command(session,"scene",scene={"kind":"begin","cardId":str(card.id),"seat":state.activeSeat,"question":"What happened?","setting":"Here","reviewedRules":True})
        self.command(session,"scene",scene={"kind":"dictate","cardId":str(card.id),"seat":state.activeSeat,"text":"It happened.","answer":"The answer"})
        for seat in range(1,len(session.get(GameModel,str(self.game.id)).players)+1):
            self.command(session,"scene",scene={"kind":"tone","cardId":str(card.id),"seat":seat,"tone":"light"})
        self.command(session,"scene",scene={"kind":"complete","cardId":str(card.id),"seat":state.activeSeat})

    def reject(self, operation):
        with self.assertRaises(HTTPException) as error:
            operation()
        self.assertEqual(error.exception.status_code,422)

    def begin(self, session, players=2):
        if players != 2:
            self.game = create_game(CreateGameInput(title="Round rules",bigPicture="A history",players=[
                {"name":str(i),"controller":"human"} for i in range(1,players+1)
            ]),session)
        self.start(session)

    def closing_turn(self, session):
        state=get_flow(self.game.id,session).state
        self.command(session,"set_focus",text=f"Focus {state.roundNumber}")
        self.contribute(session)
        while get_flow(self.game.id,session).state.step == "table_creates":
            self.contribute(session)

    def legacy_turn(self, session):
        self.closing_turn(session)
        return self.contribute(session)[0]

    def designate(self, session, subject):
        state=get_flow(self.game.id,session).state
        return self.command(session,"set_legacy",text=subject,sourceCardIds=[state.roundCardIds[0]])

    def explore(self, session, legacy_id=None):
        state=get_flow(self.game.id,session).state
        if state.step == "preserve_legacy":
            self.command(session,"finish_replacement")
        state=get_flow(self.game.id,session).state
        self.command(session,"select_legacy",legacyId=legacy_id or state.designatedLegacyId)
        parent=next(c for c in list_cards(self.game.id,session) if c.type == "Period")
        return self.contribute(session,"Event",parent.id)[0]

    def test_both_closing_pairs_for_two_to_five_seats_and_wraparound(self):
        for players in range(2,6):
            with self.subTest(players=players),Session(self.engine) as session:
                self.begin(session,players)
                for pair in [("Period","Event"),("Event","Scene")]:
                    self.closing_turn(session)
                    outer_parent=None if pair[0]=="Period" else next(c.id for c in list_cards(self.game.id,session) if c.type=="Period")
                    outer=self.create(session,pair[0],outer_parent)
                    inner=self.create(session,pair[1],outer.id)
                    if inner.type == "Scene":
                        self.complete_scene(session,inner)
                    flow=self.command(session,"advance",cardIds=[inner.id,outer.id])
                    self.assertEqual((flow.state.step,flow.state.activeSeat),("choose_legacy",(flow.state.lensSeat-2)%players+1))
                    self.assertTrue({str(outer.id),str(inner.id)} <= set(flow.state.roundCardIds))
                    chosen=self.designate(session,f"Subject {pair[0]}")
                    flow=self.explore(session,chosen.state.designatedLegacyId)
                    self.assertEqual(flow.state.lensSeat,flow.state.roundNumber%players or players)

    def test_closing_rejects_siblings_old_cards_and_non_direct_pairs(self):
        with Session(self.engine) as session:
            self.begin(session)
            self.closing_turn(session)
            old=get_flow(self.game.id,session).state.roundCardIds[0]
            period=self.create(session)
            sibling=self.create(session)
            event=self.create(session,"Event",period.id)
            scene=self.create(session,"Scene",event.id)
            self.complete_scene(session,scene)
            for ids in [[period.id,sibling.id],[period.id,scene.id],[old,event.id],[uuid4()],[event.id,event.id]]:
                self.reject(lambda:self.command(session,"advance",cardIds=ids))
            self.command(session,"advance",cardIds=[scene.id,event.id])

    def test_other_seats_still_get_one_card(self):
        with Session(self.engine) as session:
            self.begin(session)
            self.command(session,"set_focus",text="Focus")
            self.contribute(session)
            period=self.create(session)
            event=self.create(session,"Event",period.id)
            self.reject(lambda:self.command(session,"advance",cardIds=[period.id,event.id]))

    def test_new_legacy_requires_unique_current_focus_contribution_sources(self):
        with Session(self.engine) as session:
            self.begin(session)
            old=self.create(session)
            self.legacy_turn(session)
            draft=self.create(session)
            other=self.new_game(session)
            foreign=self.create(session,game=other.id)
            accepted=get_flow(self.game.id,session).state.roundCardIds[0]
            for sources in [[],[old.id],[draft.id],[foreign.id],[uuid4()],[accepted,accepted]]:
                self.reject(lambda:self.command(session,"set_legacy",text="A subject",sourceCardIds=sources))
            self.reject(lambda:self.command(session,"set_legacy",text=" ",sourceCardIds=[accepted]))
            self.reject(lambda:self.command(session,"keep_legacy"))
            designated=self.command(session,"set_legacy",text="The observatory",sourceCardIds=[accepted])
            record=designated.state.legacyRecords[0]
            self.assertEqual((record.ownerSeat,record.sourceRound,record.sourceCardIds),(2,1,[accepted]))
            self.assertEqual(designated.state.step,"select_legacy")
            self.reject(lambda:self.command(session,"advance",cardIds=[draft.id]))
            self.reject(lambda:self.command(session,"select_legacy",legacyId=uuid4()))

    def test_exploration_can_choose_another_players_old_legacy(self):
        with Session(self.engine) as session:
            self.begin(session)
            self.legacy_turn(session)
            first=self.designate(session,"The ancient observatory").state.designatedLegacyId
            self.explore(session,first)
            self.legacy_turn(session)
            second=self.designate(session,"The final archive").state.designatedLegacyId
            chosen=self.command(session,"select_legacy",legacyId=first)
            self.assertEqual(chosen.state.designatedLegacyId,second)
            self.assertEqual(chosen.state.explorationLegacyId,first)
            self.assertEqual(chosen.state.legacy,"The ancient observatory")
            self.assertEqual(chosen.state.activeSeat,1)
            record=next(item for item in chosen.state.legacyRecords if item.id==first)
            self.assertEqual(record.ownerSeat,2)
            parent=next(c.id for c in list_cards(self.game.id,session) if c.type=="Period")
            flow,_=self.contribute(session,"Event",parent)
            self.assertEqual(flow.recentActions[-1].payload["legacyId"],first)
            self.assertEqual(flow.state.roundNumber,3)
            restored=self.command(session,"undo")
            self.assertEqual((restored.state.step,restored.state.roundNumber,restored.state.explorationLegacyId),("explore_legacy",2,first))
            self.assertEqual(restored.state.designatedLegacyId,second)

    def seed_owned_legacies(self, session):
        self.begin(session,3)
        ids=[]
        for subject in ["Observatory","Archive","Voyager"]:
            self.legacy_turn(session)
            legacy=self.designate(session,subject).state.designatedLegacyId
            ids.append(legacy)
            self.explore(session,legacy)
        return ids

    def test_replacement_chain_preserves_ownership_identity_and_source_history(self):
        with Session(self.engine) as session:
            old_ids=self.seed_owned_legacies(session)
            self.legacy_turn(session)  # round 4: seat 3 replaces the first Legacy
            flow=self.designate(session,"The new observatory")
            new_id=flow.state.designatedLegacyId
            self.assertEqual((flow.state.step,flow.state.pendingLegacyId),("preserve_legacy",old_ids[0]))
            self.reject(lambda:self.command(session,"preserve_legacy",legacyId=old_ids[0],seat=3))
            self.reject(lambda:self.command(session,"preserve_legacy",legacyId=old_ids[1],seat=1))
            self.reject(lambda:self.command(session,"select_legacy",legacyId=new_id))
            flow=self.command(session,"preserve_legacy",legacyId=old_ids[0],seat=1)
            self.assertEqual(flow.state.pendingLegacyId,old_ids[1])
            flow=self.command(session,"preserve_legacy",legacyId=old_ids[1],seat=2)
            self.assertEqual(flow.state.pendingLegacyId,old_ids[2])
            flow=self.command(session,"finish_replacement")
            active=[item for item in flow.state.legacyRecords if item.status=="active"]
            self.assertEqual({item.ownerSeat:item.id for item in active},{3:new_id,1:old_ids[0],2:old_ids[1]})
            archived=next(item for item in flow.state.legacyRecords if item.id==old_ids[2])
            self.assertEqual((archived.status,archived.ownerSeat),("retired",None))
            self.reject(lambda:self.command(session,"select_legacy",legacyId=archived.id))
            moved=next(item for item in active if item.id==old_ids[0])
            self.assertEqual(moved.sourceRound,1)
            self.assertEqual([change.kind for change in moved.history],["designated","replaced","preserved"])
            self.assertEqual(flow.state.activeSeat,3)  # original explorer remains
            self.explore(session,old_ids[1])
        self.engine.dispose()
        self.engine=self.open_engine()
        with Session(self.engine) as session:
            flow=get_flow(self.game.id,session)
            self.assertEqual(len([item for item in flow.state.legacyRecords if item.status=="active"]),3)
            self.assertEqual(len(flow.state.legacyRecords),4)
            self.assertEqual(flow.state.roundNumber,5)

    def test_keep_existing_legacy_without_inventing_new_subject(self):
        with Session(self.engine) as session:
            old=self.seed_owned_legacies(session)[0]
            self.legacy_turn(session)
            flow=self.command(session,"keep_legacy")
            self.assertEqual((flow.state.step,flow.state.designatedLegacyId),("select_legacy",old))
            self.assertEqual(len(flow.state.legacyRecords),3)
            self.assertEqual(next(item for item in flow.state.legacyRecords if item.id==old).history[-1].kind,"retained")

    def test_undo_replacement_transfer_selection_and_round_restores_state(self):
        with Session(self.engine) as session:
            old=self.seed_owned_legacies(session)
            self.legacy_turn(session)
            before=get_flow(self.game.id,session).state.model_dump()
            changed=self.designate(session,"New subject")
            after_designation=changed.state.model_dump()
            self.command(session,"preserve_legacy",legacyId=old[0],seat=1)
            self.assertEqual(self.command(session,"undo").state.model_dump(),after_designation)
            self.command(session,"finish_replacement")
            selected_before=get_flow(self.game.id,session).state.model_dump()
            self.command(session,"select_legacy",legacyId=old[1])
            self.assertEqual(self.command(session,"undo").state.model_dump(),selected_before)
            self.command(session,"undo")
            self.assertEqual(self.command(session,"undo").state.model_dump(),before)
            self.assertEqual(get_flow(self.game.id,session).state.legacyRecords[0].status,"active")

    def test_duplicate_active_subject_and_previous_round_source_are_rejected(self):
        with Session(self.engine) as session:
            self.begin(session)
            self.legacy_turn(session)
            old_source=get_flow(self.game.id,session).state.roundCardIds[0]
            legacy=self.designate(session,"Observatory").state.designatedLegacyId
            self.explore(session,legacy)
            self.legacy_turn(session)
            source=get_flow(self.game.id,session).state.roundCardIds[0]
            self.reject(lambda:self.command(session,"set_legacy",text="observatory",sourceCardIds=[source]))
            self.reject(lambda:self.command(session,"set_legacy",text="Archive",sourceCardIds=[old_source]))

    def test_concurrent_preservation_commits_once_without_duplicate_ownership(self):
        with Session(self.engine) as session:
            old=self.seed_owned_legacies(session)
            self.legacy_turn(session)
            changed=self.designate(session,"New subject")
        barrier=Barrier(2)
        def preserve(seat):
            with Session(self.engine) as session:
                barrier.wait(timeout=5)
                try:
                    return apply_flow_action(self.game.id,FlowCommand(action="preserve_legacy",legacyId=old[0],seat=seat,expectedRevision=changed.revision),session).revision
                except HTTPException as error:
                    return error.status_code
        with ThreadPoolExecutor(max_workers=2) as workers:
            results=list(workers.map(preserve,[1,2]))
        self.assertEqual(sorted(results),sorted([changed.revision+1,409]))
        with Session(self.engine) as session:
            active=[item for item in get_flow(self.game.id,session).state.legacyRecords if item.status=="active"]
            self.assertEqual(len(active),len({item.ownerSeat for item in active}))
            self.assertEqual(len([item for item in active if item.id==old[0]]),1)

    def test_old_string_legacies_require_explicit_owner_and_reselect_exploration(self):
        with Session(self.engine) as session:
            self.begin(session)
            self.legacy_turn(session)
            record=session.get(FlowModel,str(self.game.id))
            old=dict(record.state)
            for field in ["legacyRecords","roundCardIds","explorationLegacyId","designatedLegacyId"]:
                old.pop(field,None)
            old.update(step="explore_legacy",legacy="Observatory",legacies=["Observatory","Archive","Voyager"])
            old["existingCardIds"]=[str(c.id) for c in list_cards(self.game.id,session)]
            record.state=old
            session.commit()
            # A saved draft must survive upgrade and target reselection.
            parent=next(c.id for c in list_cards(self.game.id,session) if c.type=="Period")
            draft=self.create(session,"Event",parent)
            loaded=get_flow(self.game.id,session)
            self.assertEqual(loaded.state.step,"select_legacy")
            self.assertTrue(all(item.status=="unassigned" and item.ownerSeat is None for item in loaded.state.legacyRecords))
            first,second,third=[item.id for item in loaded.state.legacyRecords]
            self.reject(lambda:self.command(session,"select_legacy",legacyId=first))
            self.command(session,"assign_legacy",legacyId=first,seat=2)
            self.reject(lambda:self.command(session,"assign_legacy",legacyId=second,seat=2))
            self.command(session,"assign_legacy",legacyId=second,seat=1)
            self.reject(lambda:self.command(session,"assign_legacy",legacyId=third,seat=1))
            self.command(session,"select_legacy",legacyId=first)
            self.command(session,"advance",cardIds=[draft.id])
            self.assertEqual(get_flow(self.game.id,session).state.roundNumber,2)

    def test_older_in_progress_focus_reconstructs_accepted_sources(self):
        with Session(self.engine) as session:
            self.begin(session)
            self.legacy_turn(session)
            record=session.get(FlowModel,str(self.game.id))
            raw=dict(record.state)
            accepted=raw.pop("roundCardIds")
            record.state=raw
            session.commit()
            flow=get_flow(self.game.id,session)
            self.assertEqual(flow.state.roundCardIds,accepted)
            self.command(session,"set_legacy",text="A returning subject",sourceCardIds=[accepted[0]])
