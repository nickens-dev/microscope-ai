"""Game flow regression tests using isolated on-disk SQLite databases."""
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.flow import apply_flow_action, get_flow
from app.models import FlowModel, FlowActionModel, GameModel
from app.schemas import FlowCommand, CreateGameInput
from app.main import create_game, delete_game
from test_cards import GameFixture


class FlowTests(GameFixture):
    def command(self, session, action, **values):
        if action in {"advance", "first_pass"} and "cardVersions" not in values:
            from app.provenance import version_for
            from app.models import CardModel
            values["cardVersions"] = {str(id):version_for(session.get(CardModel,str(id)),session) if session.get(CardModel,str(id)) else 0 for id in values.get("cardIds",[])}
        flow = get_flow(self.game.id, session)
        return apply_flow_action(self.game.id, FlowCommand(action=action,expectedRevision=flow.revision,**values),session)

    def prepare(self, session):
        start = self.create(session)
        end = self.create(session)
        from app.main import list_cards
        periods = [c for c in list_cards(self.game.id,session) if c.type == "Period"]
        start = min(periods,key=lambda c:c.position)
        self.command(session,"set_bookends",cardIds=[start.id,end.id])
        players = len(session.get(GameModel,str(self.game.id)).players)
        self.command(session,"palette_entry",seat=1,paletteKind="yes",text="Ancient machines")
        self.command(session,"palette_entry",seat=2,paletteKind="no",text="Time travel")
        for seat in range(3,players+1):
            self.command(session,"palette_decline",seat=seat)
        if players == 2:
            for seat in range(1,players+1):
                self.command(session,"palette_decline",seat=seat)
        for seat in range(1,players+1):
            card = self.create(session)
            self.command(session,"first_pass",seat=seat,cardIds=[card.id])
        return get_flow(self.game.id,session)

    def start(self, session):
        self.prepare(session)
        return self.command(session,"start",seat=1)

    def contribute(self, session, type="Period", parent=None):
        card = self.create(session,type,parent)
        return self.command(session,"advance",cardIds=[card.id]),card

    def designate(self, session, text):
        flow = get_flow(self.game.id,session)
        selected = self.command(session,"set_legacy",text=text,sourceCardIds=[flow.state.roundCardIds[0]])
        self.assertEqual(selected.state.step,"select_legacy")
        return self.command(session,"select_legacy",legacyId=selected.state.designatedLegacyId)

    def test_complete_round_rotates_lens_and_persists(self):
        with Session(self.engine) as session:
            self.assertEqual(get_flow(self.game.id,session).revision,0)
            started = self.start(session)
            self.assertEqual(started.state.step,"declare_focus")
            self.assertEqual(session.get(GameModel,str(self.game.id)).status,"active")
            self.command(session,"set_focus",text="The cost of discovery")
            flow,period = self.contribute(session)
            self.assertEqual((flow.state.step,flow.state.activeSeat),("table_creates",2))
            flow,_ = self.contribute(session)
            self.assertEqual((flow.state.step,flow.state.activeSeat),("lens_finishes",1))
            flow,_ = self.contribute(session)
            self.assertEqual((flow.state.step,flow.state.activeSeat),("choose_legacy",2))
            self.designate(session,"The old machines")
            flow,event = self.contribute(session,"Event",period.id)
            self.assertEqual((flow.state.step,flow.state.roundNumber,flow.state.lensSeat,flow.state.activeSeat),("declare_focus",2,2,2))
            self.assertEqual(flow.state.legacies,["The old machines"])
            self.assertEqual(flow.state.paletteYes,"Ancient machines")
            revision = flow.revision
        self.engine.dispose()
        self.engine = self.open_engine()
        with Session(self.engine) as session:
            restored = get_flow(self.game.id,session)
            self.assertEqual(restored.revision,revision)
            self.assertEqual(restored.state.roundNumber,2)
            self.assertTrue(restored.canUndo)
            self.assertEqual(restored.recentActions[-1].kind,"advance")

    def test_each_seat_gets_one_table_turn_for_two_to_five_players(self):
        for count in range(2,6):
            with self.subTest(count=count), Session(self.engine) as session:
                self.game = create_game(CreateGameInput(title="Seats",bigPicture="Premise",players=[{"name":str(i),"controller":"human"} for i in range(count)]),session)
                self.start(session)
                self.command(session,"set_focus",text="Focus")
                flow,_ = self.contribute(session)
                seats=[]
                while flow.state.step=="table_creates":
                    seats.append(flow.state.activeSeat)
                    flow,_=self.contribute(session)
                self.assertEqual(seats,list(range(2,count+1)))
                self.assertEqual(flow.state.step,"lens_finishes")

    def test_start_requires_bookends_and_focus_and_legacy_require_text(self):
        with Session(self.engine) as session:
            for action in ["start","advance","set_legacy","set_focus","finish","undo"]:
                with self.subTest(action=action), self.assertRaises(HTTPException) as raised:
                    self.command(session,action)
                self.assertEqual(raised.exception.status_code,422)
            self.start(session)
            with self.assertRaises(HTTPException):
                self.command(session,"set_focus",text=" ")
            self.command(session,"set_focus",text="Focus")
            self.contribute(session); self.contribute(session); self.contribute(session)
            with self.assertRaises(HTTPException):
                self.command(session,"set_legacy",text=" ")

    def test_contributions_must_be_new_owned_unique_and_nested(self):
        with Session(self.engine) as session:
            old=self.create(session)
            self.start(session)
            self.command(session,"set_focus",text="Focus")
            first=self.create(session); second=self.create(session)
            for ids in [[],[old.id],[uuid4()],[first.id,first.id],[first.id,second.id]]:
                with self.subTest(ids=ids), self.assertRaises(HTTPException):
                    self.command(session,"advance",cardIds=ids)
            child=self.create(session,"Event",first.id)
            flow=self.command(session,"advance",cardIds=[first.id,child.id])
            self.assertEqual(flow.state.step,"table_creates")
            with self.assertRaises(HTTPException):
                self.command(session,"advance",cardIds=[first.id])

    def test_stale_revision_rejected_without_duplicate_action(self):
        with Session(self.engine) as session:
            started=self.start(session)
            self.command(session,"set_focus",text="First")
        with Session(self.engine) as session:
            with self.assertRaises(HTTPException) as raised:
                apply_flow_action(self.game.id,FlowCommand(action="set_focus",expectedRevision=started.revision,text="Stale"),session)
            self.assertEqual(raised.exception.status_code,409)
            flow=get_flow(self.game.id,session)
            self.assertEqual(flow.state.focus,"First")
            self.assertEqual(flow.revision,started.revision+1)

    def test_undo_is_logged_and_cards_remain(self):
        with Session(self.engine) as session:
            self.start(session)
            self.command(session,"set_focus",text="Focus")
            flow,card=self.contribute(session)
            undo=self.command(session,"undo")
            self.assertEqual(undo.state.step,"lens_creates")
            self.assertEqual(undo.revision,flow.revision+1)
            self.assertEqual(undo.recentActions[-1].kind,"undo")
            # The same card can be submitted again after undoing its contribution.
            self.command(session,"advance",cardIds=[card.id])
            self.command(session,"undo")
            self.command(session,"undo")
            reset=self.command(session,"undo")
            while reset.canUndo:
                reset=self.command(session,"undo")
            self.assertEqual(reset.state.step,"setup")
            self.assertFalse(reset.canUndo)
            self.assertEqual(session.get(GameModel,str(self.game.id)).status,"setup")

    def test_finish_and_undo_restore_status(self):
        with Session(self.engine) as session:
            self.start(session)
            completed=self.command(session,"finish")
            self.assertEqual(completed.state.step,"complete")
            self.assertEqual(session.get(GameModel,str(self.game.id)).status,"complete")
            with self.assertRaises(HTTPException):
                self.command(session,"set_focus",text="No")
            self.command(session,"undo")
            self.assertEqual(session.get(GameModel,str(self.game.id)).status,"active")

    def test_legacy_exploration_rejects_period(self):
        with Session(self.engine) as session:
            self.start(session)
            self.command(session,"set_focus",text="Focus")
            self.contribute(session);self.contribute(session);self.contribute(session)
            self.designate(session,"Legacy")
            period=self.create(session)
            with self.assertRaises(HTTPException):
                self.command(session,"advance",cardIds=[period.id])

    def test_delete_history_removes_flow_and_action_log(self):
        with Session(self.engine) as session:
            self.start(session)
            delete_game(self.game.id,session)
        with Session(self.engine) as session:
            self.assertEqual(session.scalar(select(func.count()).select_from(FlowModel)),0)
            self.assertEqual(session.scalar(select(func.count()).select_from(FlowActionModel)),0)
            with self.assertRaises(HTTPException) as raised:
                get_flow(self.game.id,session)
            self.assertEqual(raised.exception.status_code,404)


    def test_lens_table_order_and_legacy_seat_wrap_around(self):
        with Session(self.engine) as session:
            self.game = create_game(CreateGameInput(title="Wrap",bigPicture="Premise",players=[
                {"name":str(i),"controller":"human"} for i in range(3)
            ]),session)
            self.start(session)
            for lens in [1,2,3]:
                self.command(session,"set_focus",text=f"Focus {lens}")
                flow,period=self.contribute(session)
                seats=[]
                while flow.state.step=="table_creates":
                    seats.append(flow.state.activeSeat)
                    flow,_=self.contribute(session)
                self.assertEqual(seats,[(lens+i-1)%3+1 for i in [1,2]])
                self.assertEqual(flow.state.activeSeat,lens)
                flow,_=self.contribute(session)
                self.assertEqual(flow.state.activeSeat,(lens-2)%3+1)
                self.designate(session,f"Legacy {lens}")
                flow,_=self.contribute(session,"Event",period.id)
                self.assertEqual(flow.state.lensSeat,lens%3+1)
            self.assertEqual(flow.state.roundNumber,4)
            self.assertEqual(flow.state.legacies,["Legacy 1","Legacy 2","Legacy 3"])

    def test_concurrent_start_commits_exactly_once(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        with Session(self.engine) as session:
            prepared=self.prepare(session)
        barrier=Barrier(2)
        def start_once():
            with Session(self.engine) as session:
                barrier.wait(timeout=5)
                try:
                    return apply_flow_action(self.game.id,FlowCommand(action="start",expectedRevision=prepared.revision,seat=1),session).revision
                except HTTPException as error:
                    return error.status_code
        with ThreadPoolExecutor(max_workers=2) as workers:
            results=list(workers.map(lambda _:start_once(),range(2)))
        self.assertEqual(sorted(results),sorted([prepared.revision+1,409]))
        with Session(self.engine) as session:
            self.assertEqual(get_flow(self.game.id,session).revision,prepared.revision+1)
