"""Card persistence, hierarchy, and game isolation regression tests."""
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine, event, select, func
from sqlalchemy.orm import Session
from app.database import Base
from app.main import create_game, create_card, list_cards, update_card, delete_game
from app.models import CardModel, FlowModel
from app.schemas import CreateGameInput, CreateCardInput, CardContentInput, FlowState

class GameFixture(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.url = f"sqlite:///{Path(self.directory.name).as_posix()}/test.db"
        self.engine = self.open_engine()
        Base.metadata.create_all(self.engine)
        with Session(self.engine) as session:
            self.game = self.new_game(session)

    def open_engine(self):
        engine = create_engine(self.url)
        @event.listens_for(engine, "connect")
        def enforce_fk(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
        return engine

    def tearDown(self):
        self.engine.dispose()
        self.directory.cleanup()

    def new_game(self, session):
        return create_game(CreateGameInput(title="Test", bigPicture="Premise", players=[
            {"name":"A", "controller":"human"}, {"name":"B", "controller":"human"},
        ]), session)

    def create(self, session, type="Period", parent=None, game=None):
        flow = session.get(FlowModel, str(game or self.game.id))
        end = flow.state.get("endingPeriodId") if flow and type == "Period" else None
        return create_card(game or self.game.id, CreateCardInput(type=type, parentId=parent, title="Card", summary="Description", beforeId=end), session)

class CardTests(GameFixture):
    def setUp(self):
        super().setUp()
        # Generic card tests cover existing active histories; setup has its own gates.
        with Session(self.engine) as session:
            session.add(FlowModel(game_id=str(self.game.id), revision=0, state=FlowState(step="declare_focus").model_dump()))
            session.commit()

    def test_restart_restores_tree_order_and_content(self):
        with Session(self.engine) as session:
            period = self.create(session)
            second = self.create(session)
            event = self.create(session, "Event", period.id)
            scene = self.create(session, "Scene", event.id)
            update_card(self.game.id, scene.id, CardContentInput(title="  Question  ", summary="Summary", body="Details", notes="Notes", tone="dark"), session)
        self.engine.dispose()
        self.engine = self.open_engine()
        with Session(self.engine) as session:
            cards = {card.id:card for card in list_cards(self.game.id, session)}
            self.assertEqual(len(cards), 4)
            self.assertEqual((cards[period.id].position, cards[second.id].position), (0,1))
            self.assertEqual(cards[event.id].parent_id, period.id)
            self.assertEqual(cards[scene.id].parent_id, event.id)
            c = cards[scene.id]
            self.assertEqual((c.title,c.summary,c.body,c.notes,c.tone), ("Question","Summary","Details","Notes","dark"))

    def test_empty_game(self):
        with Session(self.engine) as session:
            self.assertEqual(list_cards(self.game.id, session), [])

    def test_invalid_hierarchy(self):
        with Session(self.engine) as session:
            period = self.create(session)
            event = self.create(session,"Event",period.id)
            scene = self.create(session,"Scene",event.id)
            for type,parent in [("Scene",None),("Period",period.id),("Scene",period.id),("Event",scene.id)]:
                with self.subTest(type=type,parent=parent), self.assertRaises(HTTPException) as raised:
                    self.create(session,type,parent)
                self.assertEqual(raised.exception.status_code,422)
            self.assertEqual(len(list_cards(self.game.id,session)),3)

    def test_cross_game_isolation(self):
        with Session(self.engine) as session:
            period = self.create(session)
            other = self.new_game(session)
            with self.assertRaises(HTTPException) as raised:
                self.create(session,"Event",period.id,other.id)
            self.assertEqual(raised.exception.status_code,404)
            with self.assertRaises(HTTPException) as raised:
                update_card(other.id,period.id,CardContentInput(title="Changed"),session)
            self.assertEqual(raised.exception.status_code,404)
            self.assertEqual(list_cards(other.id,session),[])

    def test_missing_resources(self):
        with Session(self.engine) as session:
            for operation in [lambda:list_cards(uuid4(),session),lambda:self.create(session,game=uuid4()),lambda:self.create(session,"Event",uuid4()),lambda:update_card(self.game.id,uuid4(),CardContentInput(title="Missing"),session)]:
                with self.assertRaises(HTTPException) as raised:
                    operation()
                self.assertEqual(raised.exception.status_code,404)

    def test_validation_and_immutable_structure(self):
        for data in [{"title":" "},{"title":"x"*201},{"title":"Valid","tone":"grey"},{"title":"Valid","parentId":str(uuid4())},{"title":"Valid","type":"Scene"}]:
            with self.subTest(data=data), self.assertRaises(ValidationError):
                CardContentInput(**data)

    def test_delete_game_cascades_nested_cards(self):
        with Session(self.engine) as session:
            period = self.create(session)
            event = self.create(session,"Event",period.id)
            self.create(session,"Scene",event.id)
            delete_game(self.game.id,session)
        with Session(self.engine) as session:
            self.assertEqual(session.scalar(select(func.count()).select_from(CardModel)),0)
