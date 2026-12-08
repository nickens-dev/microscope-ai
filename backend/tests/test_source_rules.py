"""Corrections checked against the supplied Microscope main text pp.33,43–46,51."""
from sqlalchemy.orm import Session
from app.flow import get_flow
from test_cards import GameFixture
import test_scenes_sessions


class SourceRulesTests(GameFixture):
    command=test_scenes_sessions.SceneSessionTests.command
    prepare=test_scenes_sessions.SceneSessionTests.prepare
    start=test_scenes_sessions.SceneSessionTests.start
    contribute=test_scenes_sessions.SceneSessionTests.contribute
    scene=test_scenes_sessions.SceneSessionTests.scene
    begin=test_scenes_sessions.SceneSessionTests.begin
    play=test_scenes_sessions.SceneSessionTests.play
    reject=test_scenes_sessions.SceneSessionTests.reject

    def test_one_proposal_per_player_including_original_and_automatic_tie_break(self):
        with Session(self.engine) as session:
            _,card=self.begin(session,'played',players=3);self.play(session,card)
            narrated=self.scene(session,'narrate',card.id,seat=1,text='A red door appears.',entryKind='world',perception='My character sees the door and stops.')
            target=narrated.state.scenes[str(card.id)].transcript[-1].id
            self.reject(lambda:self.scene(session,'start_push',card.id,seat=1,targetId=target,text='A blue door.',reviewedRules=True))
            pushed=self.scene(session,'start_push',card.id,seat=2,targetId=target,text='A blue door appears.',reviewedRules=True)
            self.reject(lambda:self.scene(session,'propose',card.id,seat=2,text='A green door instead.'))
            pushed=self.scene(session,'propose',card.id,seat=3,text='There is no door.')
            proposals=pushed.state.scenes[str(card.id)].push.proposals
            self.scene(session,'open_vote',card.id,reviewedRules=True)
            for seat,proposal in zip([1,2,3],proposals):self.scene(session,'vote',card.id,seat=seat,supports=[{'proposalId':proposal['id'],'strength':3}])
            ready=get_flow(self.game.id,session).state.scenes[str(card.id)]
            self.assertEqual(ready.order,[3,2,1])
            self.assertEqual(ready.push.winnerId,proposals[2]['id'])
            self.reject(lambda:self.scene(session,'resolve_push',card.id,seat=1,proposalId=proposals[0]['id'],reviewedRules=True,reason='Arbitrary table override'))
            result=self.scene(session,'resolve_push',card.id,seat=3,resolutionMode='narrate',text='The wall is continuous stone; everyone sees the absence of a door.')
            self.assertEqual(result.state.scenes[str(card.id)].pushes[-1].enactmentMode,'narrate')
            self.assertEqual(result.state.scenes[str(card.id)].transcript[-1].seat,3)

    def test_unseen_proactive_push_wins_without_counterproposal_or_vote(self):
        with Session(self.engine) as session:
            _,card=self.begin(session,'played');self.play(session,card)
            result=self.scene(session,'start_push',card.id,seat=2,text='An unseen warning light starts blinking.',pushScope='unseen',reviewedRules=True)
            self.assertIsNone(result.state.scenes[str(card.id)].push.targetId)
            self.scene(session,'open_vote',card.id,reviewedRules=True)
            result=self.scene(session,'resolve_push',card.id,seat=2)
            self.assertEqual(result.state.scenes[str(card.id)].pushes[-1].ruling,'No counterproposal')
            self.assertEqual(result.state.scenes[str(card.id)].pushes[-1].votes,[])

    def test_world_facts_need_perception_background_characters_still_act_and_think(self):
        with Session(self.engine) as session:
            _,card=self.begin(session,'played')
            self.scene(session,'cast',card.id,seat=2,character='A quiet attendant',role='background',reviewedRules=True)
            self.scene(session,'cast',card.id,seat=1,character='The keeper',reviewedRules=True)
            self.reject(lambda:self.scene(session,'thought',card.id,seat=2))
            self.scene(session,'thought',card.id,seat=2,text='I hope nobody notices me.')
            self.scene(session,'thought',card.id,seat=1,text='What is behind the door?')
            self.scene(session,'narrate',card.id,seat=2,text='I sweep the floor quietly.')
            self.reject(lambda:self.scene(session,'narrate',card.id,text='A remote planet explodes.',entryKind='world'))
            self.scene(session,'narrate',card.id,text='I see the light through the window and gasp.',entryKind='world',perception='The flash is visible through the window.')

    def test_character_fate_is_pushable_but_decisions_are_not(self):
        with Session(self.engine) as session:
            _,card=self.begin(session,'played');self.play(session,card)
            result=self.scene(session,'narrate',card.id,text='The falling beam hits me.',entryKind='character_fate')
            target=result.state.scenes[str(card.id)].transcript[-1].id
            self.scene(session,'start_push',card.id,seat=2,targetId=target,text='The beam narrowly misses.',reviewedRules=True)

    def test_initial_tone_disagreement_requires_final_table_decision(self):
        with Session(self.engine) as session:
            _,card=self.begin(session)
            self.scene(session,'dictate',card.id,text='The keeper saves the map.',answer='The keeper.')
            self.scene(session,'tone',card.id,seat=1,tone='light');self.scene(session,'tone',card.id,seat=2,tone='dark')
            self.reject(lambda:self.scene(session,'complete',card.id))
            result=self.scene(session,'complete',card.id,tableTone='light',reviewedRules=True)
            self.assertEqual(result.state.scenes[str(card.id)].tone,'light')
