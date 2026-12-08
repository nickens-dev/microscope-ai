"""Rule acceptance gates for chronology and collaborative setup."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.main import create_card, list_cards, update_card, create_game
from app.schemas import CreateCardInput, CardContentInput, CreateGameInput, FlowCommand
from app.flow import apply_flow_action, get_flow
from test_cards import GameFixture


class SetupTests(GameFixture):
    def command(self, session, action, **values):
        if action in {"advance", "first_pass"} and "cardVersions" not in values:
            from app.provenance import version_for
            from app.models import CardModel
            values["cardVersions"] = {str(id):version_for(session.get(CardModel,str(id)),session) if session.get(CardModel,str(id)) else 0 for id in values.get("cardIds",[])}
        current = get_flow(self.game.id,session)
        return apply_flow_action(self.game.id,FlowCommand(action=action,expectedRevision=current.revision,**values),session)

    def bounds(self, session):
        first, last = self.create(session), self.create(session)
        self.command(session,"set_bookends",cardIds=[first.id,last.id])
        return first,last

    def reject(self, operation):
        with self.assertRaises(HTTPException) as error:
            operation()
        self.assertEqual(error.exception.status_code,422)

    def insert(self, session, type="Period", parent=None, before=None):
        return create_card(self.game.id,CreateCardInput(type=type,parentId=parent,beforeId=before,title="Inserted",summary="Description"),session)

    def test_explicit_described_outer_bookends_required(self):
        with Session(self.engine) as session:
            first, middle, last = self.create(session),self.create(session),self.create(session)
            for ids in [[first.id,first.id],[last.id,first.id],[middle.id,last.id],[first.id,uuid4()]]:
                self.reject(lambda:self.command(session,"set_bookends",cardIds=ids))
            update_card(self.game.id,first.id,CardContentInput(title="Beginning"),session)
            self.reject(lambda:self.command(session,"set_bookends",cardIds=[first.id,last.id]))
            update_card(self.game.id,first.id,CardContentInput(title="Beginning",body="The beginning",tone="dark"),session)
            self.command(session,"set_bookends",cardIds=[first.id,last.id])
            self.reject(lambda:self.command(session,"start",seat=1))
            self.assertEqual(get_flow(self.game.id,session).state.setupPhase,"palette")

    def test_bounded_insertion_and_sibling_positions_survive_restart(self):
        with Session(self.engine) as session:
            first,last = self.bounds(session)
            middle = self.insert(session,before=last.id)
            earlier = self.insert(session,before=middle.id)
            self.reject(lambda:self.insert(session,before=first.id))
            self.reject(lambda:self.insert(session))
            event1 = self.insert(session,"Event",first.id)
            event0 = self.insert(session,"Event",first.id,event1.id)
            self.insert(session,"Event",last.id)
            self.reject(lambda:self.insert(session,"Event",last.id,event1.id))
            self.reject(lambda:self.insert(session,before=uuid4()))
        self.engine.dispose()
        self.engine = self.open_engine()
        with Session(self.engine) as session:
            cards = list_cards(self.game.id,session)
            periods = sorted((c for c in cards if c.type == "Period"),key=lambda c:c.position)
            self.assertEqual([c.id for c in periods],[first.id,earlier.id,middle.id,last.id])
            self.assertEqual([c.position for c in periods],[0,1,2,3])
            events = sorted((c for c in cards if c.parent_id == first.id),key=lambda c:c.position)
            self.assertEqual([c.id for c in events],[event0.id,event1.id])
            self.assertEqual(get_flow(self.game.id,session).state.endingPeriodId,str(last.id))

    def test_palette_passes_participation_and_first_pass_any_order(self):
        with Session(self.engine) as session:
            first,last = self.bounds(session)
            self.command(session,"palette_entry",seat=2,paletteKind="no",text="Time travel")
            self.reject(lambda:self.command(session,"palette_decline",seat=2))
            self.reject(lambda:self.command(session,"palette_entry",seat=1,text=" "))
            self.reject(lambda:self.command(session,"palette_entry",seat=3,text="Magic"))
            flow = self.command(session,"palette_entry",seat=1,text="Ancient machines")
            self.assertEqual((flow.state.palettePass,flow.state.paletteParticipants),(2,[]))
            self.command(session,"palette_decline",seat=1)
            self.assertEqual(get_flow(self.game.id,session).state.setupPhase,"palette")
            old = self.insert(session,"Event",first.id)
            flow = self.command(session,"palette_entry",seat=2,text="Prophecy")
            self.assertEqual(flow.state.setupPhase,"first_pass")
            self.assertEqual(len(flow.state.paletteEntries),3)
            self.reject(lambda:self.command(session,"palette_decline",seat=1))
            self.reject(lambda:self.command(session,"first_pass",seat=1,cardIds=[old.id]))
            self.reject(lambda:self.insert(session,"Scene",old.id))
            fresh = self.insert(session,"Event",last.id)
            update_card(self.game.id,fresh.id,CardContentInput(title="Draft"),session)
            self.reject(lambda:self.command(session,"first_pass",seat=2,cardIds=[fresh.id]))
            update_card(self.game.id,fresh.id,CardContentInput(title="Event",summary="Outcome",tone="dark"),session)
            self.command(session,"first_pass",seat=2,cardIds=[fresh.id])
            self.reject(lambda:self.command(session,"first_pass",seat=2,cardIds=[fresh.id]))
            self.reject(lambda:self.command(session,"first_pass",seat=1,cardIds=[fresh.id]))
            self.reject(lambda:self.command(session,"start",seat=2))
            period = self.insert(session,before=last.id)
            flow = self.command(session,"first_pass",seat=1,cardIds=[period.id])
            self.assertEqual(flow.state.setupPhase,"choose_lens")
            self.reject(lambda:self.command(session,"start",seat=3))
            flow = self.command(session,"start",seat=2)
            self.assertEqual((flow.state.step,flow.state.activeSeat,flow.state.lensSeat),("declare_focus",2,2))
            scene = self.insert(session,"Scene",fresh.id)
            earlier_scene = self.insert(session,"Scene",fresh.id,scene.id)
            scenes=sorted((c for c in list_cards(self.game.id,session) if c.parent_id == fresh.id),key=lambda c:c.position)
            self.assertEqual([c.id for c in scenes],[earlier_scene.id,scene.id])
        self.engine.dispose()
        self.engine = self.open_engine()
        with Session(self.engine) as session:
            state=get_flow(self.game.id,session).state
            self.assertEqual(state.firstPassCards,{"2":str(fresh.id),"1":str(period.id)})
            self.assertEqual(state.paletteNo,"Time travel")
            self.assertEqual(state.lensSeat,2)

    def test_setup_undo_restores_participation_without_deleting_cards(self):
        with Session(self.engine) as session:
            self.bounds(session)
            self.command(session,"palette_decline",seat=2)
            self.command(session,"palette_decline",seat=1)
            card = self.create(session)
            self.command(session,"first_pass",seat=2,cardIds=[card.id])
            flow=self.command(session,"undo")
            self.assertEqual(flow.state.firstPassCards,{})
            self.command(session,"first_pass",seat=2,cardIds=[card.id])
            self.command(session,"undo")
            flow=self.command(session,"undo")
            self.assertEqual(flow.state.setupPhase,"palette")
            self.assertEqual(flow.state.paletteParticipants,[2])
            self.assertEqual(len(list_cards(self.game.id,session)),3)

    def test_first_pass_requires_every_original_seat_two_to_five(self):
        for count in range(2,6):
            with self.subTest(count=count),Session(self.engine) as session:
                self.game=create_game(CreateGameInput(title="Seats",bigPicture="History",players=[{"name":str(s),"controller":"human"} for s in range(count)]),session)
                first,last=self.bounds(session)
                for seat in reversed(range(1,count+1)):
                    self.command(session,"palette_decline",seat=seat)
                for seat in reversed(range(1,count+1)):
                    event=self.insert(session,"Event",first.id)
                    flow=self.command(session,"first_pass",seat=seat,cardIds=[event.id])
                    self.assertEqual(flow.state.setupPhase,"choose_lens" if seat == 1 else "first_pass")
                flow=self.command(session,"start",seat=count)
                self.assertEqual(flow.state.activeSeat,count)

    def test_concurrent_insertions_preserve_distinct_order(self):
        with Session(self.engine) as session:
            first,last=self.bounds(session)
        barrier=Barrier(2)
        def insert_once(_):
            with Session(self.engine) as session:
                barrier.wait(timeout=5)
                return self.insert(session,before=last.id).id
        with ThreadPoolExecutor(max_workers=2) as workers:
            inserted=list(workers.map(insert_once,range(2)))
        with Session(self.engine) as session:
            periods=sorted(list_cards(self.game.id,session),key=lambda c:c.position)
            self.assertEqual([c.position for c in periods],[0,1,2,3])
            self.assertEqual(set(c.id for c in periods[1:3]),set(inserted))
            self.assertEqual(periods[-1].id,last.id)

    def test_existing_active_flow_keeps_turn_and_can_designate_bounds(self):
        from app.models import FlowModel
        with Session(self.engine) as session:
            first,last=self.create(session),self.create(session)
            old={"step":"table_creates","roundNumber":3,"lensSeat":2,"activeSeat":1,"focus":"Old Focus","paletteYes":"Old free text"}
            record=session.get(FlowModel,str(self.game.id))
            record.state=old
            session.commit()
            flow=self.command(session,"set_bookends",cardIds=[first.id,last.id])
            self.assertEqual((flow.state.step,flow.state.roundNumber,flow.state.focus),("table_creates",3,"Old Focus"))
            self.assertEqual(flow.state.paletteYes,"Old free text")
            self.assertEqual(flow.state.paletteEntries,[])
            self.insert(session,before=last.id)
            self.reject(lambda:self.insert(session))
