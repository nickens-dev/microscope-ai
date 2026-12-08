"""Source fidelity, six-die Oracle mapping, and reference/game isolation."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib,json
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select,func
from sqlalchemy.orm import Session
from app.reference import seed_library,SEEDS,list_decks,get_deck,list_oracles,roll_oracle,OracleRoll
from app.models import ReferenceResourceModel,ReferenceCardModel,GameModel,CardModel,FlowModel,FlowActionModel,ContributionModel
from app.main import delete_game
from test_cards import GameFixture


class ReferenceTests(GameFixture):
    def setUp(self):
        super().setUp();seed_library(self.engine)

    def test_source_cards_keep_hierarchy_authors_and_uncertainty(self):
        with Session(self.engine) as session:
            deck=get_deck('magical-girl-godborn-v1',q='',session=session)
            self.assertEqual((deck['totalCards'],deck['matchedCards']),(27,27))
            self.assertEqual({kind:sum(c['kind']==kind for c in deck['cards']) for kind in ['Period','Event','Scene']},{'Period':7,'Event':14,'Scene':6})
            ids={card['id']:card for card in deck['cards']}
            for card in deck['cards']:
                self.assertTrue(card['author'])
                if card['kind']!='Period':self.assertEqual(ids[card['parentId']]['kind'],{'Event':'Period','Scene':'Event'}[card['kind']])
                if card['kind']=='Scene':self.assertNotIn('answer',card);self.assertTrue(card['issues'])
            ambiguous=[c for c in deck['cards'] if c['tone'] is None]
            self.assertEqual({c['title'] for c in ambiguous},{'The Resistance','Why does ‘The Black Rose’ oppose the godborn?','Backlash'})
            self.assertTrue(any('Subterfuge' in issue for issue in deck['issues']))
            self.assertFalse(any(c['title']=='Subterfuge' for c in deck['cards']))
            self.assertEqual(deck['sourceHash'],hashlib.sha256(deck['sourceText'].encode()).hexdigest())
            self.assertEqual((len(deck['palette']['yes']),len(deck['palette']['no'])),(6,5))

    def test_reference_search_is_read_only_and_literal(self):
        with Session(self.engine) as session:
            result=get_deck('magical-girl-godborn-v1',q='agatha',kind='Scene',session=session)
            self.assertGreater(result['matchedCards'],0)
            self.assertTrue(all(c['kind']=='Scene' for c in result['cards']))
            self.assertEqual(get_deck('magical-girl-godborn-v1',q='%',session=session)['matchedCards'],0)
            self.assertTrue(result['referenceOnly'])
            self.assertEqual(session.scalar(select(func.count()).select_from(CardModel)),0)
            self.assertEqual(session.scalar(select(func.count()).select_from(FlowModel)),0)

    def test_seed_is_idempotent_and_game_deletion_keeps_library(self):
        seed_library(self.engine);self.engine.dispose();self.engine=self.open_engine();seed_library(self.engine)
        with Session(self.engine) as session:
            self.assertEqual(session.scalar(select(func.count()).select_from(ReferenceResourceModel)),2)
            self.assertEqual(session.scalar(select(func.count()).select_from(ReferenceCardModel)),27)
            delete_game(self.game.id,session)
            self.assertEqual(session.scalar(select(func.count()).select_from(GameModel)),0)
            self.assertEqual(session.scalar(select(func.count()).select_from(ReferenceCardModel)),27)

    def test_seed_source_changes_require_new_version(self):
        data=json.loads((SEEDS/'to-the-stars-v1.json').read_text(encoding='utf-8'));data['name']='Changed source'
        with TemporaryDirectory() as temporary:
            (Path(temporary)/'changed.json').write_text(json.dumps(data),encoding='utf-8')
            with self.assertRaises(ValueError):seed_library(self.engine,Path(temporary))
        with Session(self.engine) as session:
            self.assertEqual(list_oracles(session)[0]['name'],'To the Stars')

    def test_oracle_six_dice_overlap_and_swap_match_source(self):
        with Session(self.engine) as session:
            dice=[6,6,5,1,3,4]
            result=roll_oracle('to-the-stars-v1',OracleRoll(dice=dice),session)
            self.assertEqual(result['bigPicture'],'Rejection of secret society strengthens mutations.')
            swapped=roll_oracle('to-the-stars-v1',OracleRoll(dice=dice,swap=True),session)
            self.assertEqual(swapped['bigPicture'],'Rejection of mutations strengthens secret society.')
            self.assertEqual(swapped['dice'],dice)
            first=roll_oracle('to-the-stars-v1',OracleRoll(dice=[1]*6),session)
            self.assertEqual((first['elementA'],first['elementB']),('star','space travel'))
            last=roll_oracle('to-the-stars-v1',OracleRoll(dice=[6]*6),session)
            self.assertEqual((last['elementA'],last['elementB']),('political party','naturalism'))

    def test_oracle_validation_random_range_and_no_game_changes(self):
        for dice in [[1]*5,[1]*7,[0]*6,[7]*6,[True]*6,[1.1]*6]:
            with self.subTest(dice=dice),self.assertRaises(ValidationError):OracleRoll(dice=dice)
        with Session(self.engine) as session:
            for _ in range(12):
                result=roll_oracle('to-the-stars-v1',OracleRoll(),session)
                self.assertTrue(all(1<=value<=6 for value in result['dice']))
                self.assertIn('App-authored',result['paletteProvenance'])
            for model,count in [(GameModel,1),(CardModel,0),(FlowActionModel,0),(ContributionModel,0)]:
                self.assertEqual(session.scalar(select(func.count()).select_from(model)),count)
            with self.assertRaises(HTTPException) as error:roll_oracle('missing',OracleRoll(),session)
            self.assertEqual(error.exception.status_code,404)
