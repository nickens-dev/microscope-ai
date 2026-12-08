import { useEffect, useRef, useState } from "react";
import { actOnFlow, getFlow } from "./api/games.js";

const empty = {text:"",answer:"",question:"",setting:"",reason:"",mode:"dictated",role:"main",character:"",requiredCharacter:"",required:"",banned:"",kind:"character_action",tone:"ambiguous",tableTone:"",perception:"",scope:"character_perception",resolution:"play",reviewed:false,moot:false,unseen:false,knowledge:false,affected:[],proposal:"",secondProposal:"",strength:1,secondStrength:1,actor:""};

export default function ScenePanel({ card, cards, game, flow, blocked, onState, onBusy, onDirty }) {
  const [draft,setDraft] = useState(empty);
  const [saving,setSaving] = useState(false);
  const [error,setError] = useState("");
  const [correcting,setCorrecting] = useState(false);
  const guard = useRef(false);
  const dirty = JSON.stringify(draft) !== JSON.stringify(empty) || correcting;
  useEffect(() => {onDirty(dirty)},[dirty,onDirty]);
  useEffect(() => () => onDirty(false),[onDirty]);
  const change = (key,value) => setDraft(current => ({...current,[key]:value}));
  const state = flow?.state;
  const scene = state?.scenes?.[card.id];
  const phase = scene?.phase;
  const players = game.players;
  const name = seat => players.find(p => p.seat === seat)?.name || "Unknown";
  let eligible = players.map(p => p.seat);
  if (!scene || phase === "dictation") eligible = [scene?.creatorSeat || state?.activeSeat];
  if (phase === "cast") eligible = [scene.order[scene.cast.length]];
  if (phase === "thoughts") eligible = [scene.order[scene.thoughts.length]];
  if (phase === "closure") eligible = eligible.filter(seat => !scene.closureConfirmations.includes(seat));
  if (phase === "push_votes") eligible = eligible.filter(seat => !scene.push.votedSeats.includes(seat));
  const winning = phase === "push_resolve" ? [...scene.push.proposals].sort((a,b)=>(scene.push.totals[b.id]-scene.push.totals[a.id]) || scene.order.indexOf(a.seat)-scene.order.indexOf(b.seat))[0] : null;
  if(winning)eligible=[winning.seat];
  const suggested = phase === "tone" ? eligible.find(seat=>!scene.toneViews[String(seat)]) || eligible[0] : eligible[0];
  const actor = eligible.includes(Number(draft.actor)) ? Number(draft.actor) : suggested;
  const disabled = saving || blocked || !flow || state?.sessionStatus === "paused" || Boolean(state?.activeSceneId && state.activeSceneId !== card.id);
  const last = scene?.transcript.at(-1);

  async function act(kind, extra={}) {
    if (disabled || guard.current) return;
    guard.current=true;setSaving(true);onBusy(true);setError("");
    try {
      const saved=await actOnFlow(game.id,{action:"scene",expectedRevision:flow.revision,scene:{kind,cardId:card.id,seat:actor,...extra}});
      onState(saved);setDraft(empty);setCorrecting(false);onDirty(false);
    } catch(error) {
      setError(error.message);
      if(error.status===409) {try {onState(await getFlow(game.id))} catch { /* Preserve input and report the conflict. */ }}
    } finally {guard.current=false;setSaving(false);onBusy(false)}
  }
  const review = <label className="check"><input type="checkbox" checked={draft.reviewed} onChange={e=>change("reviewed",e.target.checked)} />The table reviewed established facts, character authority, and applicable rules.</label>;
  const text = <label>{phase === "cast" ? "Character / force / background role" : "Narration, proposal, or explanation"}<textarea value={draft.text} onChange={e=>change("text",e.target.value)} maxLength={20000} /></label>;
  const answer = <label>Answer to the Question<textarea value={draft.answer} onChange={e=>change("answer",e.target.value)} maxLength={10000} /></label>;
  const questionFields = <><label>Question<textarea value={draft.question} onChange={e=>change("question",e.target.value)} maxLength={2000} /></label><label>Setting and immediate situation<textarea value={draft.setting} onChange={e=>change("setting",e.target.value)} maxLength={10000} /></label></>;
  const tone = <label>Tone view<select value={draft.tone} onChange={e=>change("tone",e.target.value)}><option value="ambiguous">Ambiguous</option><option value="light">Light</option><option value="dark">Dark</option></select></label>;

  return <section className="scene-panel">
    <h3>Scene lifecycle {scene ? `· ${scene.mode} · ${phase.replaceAll("_"," ")}` : "· not started"}</h3>
    {error && <p role="alert" className="card-error">{error}</p>}
    {state?.sessionStatus === "paused" && <p>The session is paused. Resume to continue this Scene.</p>}
    {scene && <><p><strong>Question:</strong> {scene.question}</p><p><strong>Setting:</strong> {scene.setting}</p></>}
    <fieldset disabled={disabled}>
      <label>Acting player<select value={actor || ""} onChange={e=>change("actor",e.target.value)}>{eligible.map(seat=><option key={seat} value={seat}>{name(seat)}</option>)}</select></label>
      {!scene && <>
        <p>Only a new Scene from the current contribution turn can begin. Establish the Question without answering it, and review the enclosing Event's facts.</p>
        <label>Mode<select value={state?.step === "explore_legacy" ? "dictated" : draft.mode} onChange={e=>change("mode",e.target.value)}><option value="dictated">Dictated · creator narrates and answers</option>{state?.step !== "explore_legacy" && <option value="played">Played · cast, thoughts, play, closure</option>}</select></label>
        {questionFields}
        {draft.mode === "played" && state?.step !== "explore_legacy" && <><label>Required characters/categories · up to two, one per line<textarea value={draft.required} onChange={e=>change("required",e.target.value)} /></label><label>Banned characters/categories · up to two, one per line<textarea value={draft.banned} onChange={e=>change("banned",e.target.value)} /></label><p>Bans must not indirectly require everyone else. The table reviews category restrictions.</p></>}
        {review}
        <button type="button" disabled={!draft.question.trim() || !draft.setting.trim() || !draft.reviewed} onClick={()=>act("begin",{mode:state.step === "explore_legacy" ? "dictated" : draft.mode,question:draft.question,setting:draft.setting,requiredCharacters:draft.mode === "played" ? draft.required.split("\n").map(s=>s.trim()).filter(Boolean) : [],bannedCharacters:draft.mode === "played" ? draft.banned.split("\n").map(s=>s.trim()).filter(Boolean) : [],reviewedRules:draft.reviewed})}>Begin Scene</button>
      </>}
      {phase === "dictation" && <>{text}{answer}<button type="button" onClick={()=>act("dictate",{text:draft.text,answer:draft.answer})}>Record narration and answer</button></>}
      {scene && ["dictation","cast","thoughts"].includes(phase) && <details><summary>Correct Scene setup before play</summary>
        <p>{name(scene.creatorSeat)} can restart setup with an explicit reason. Earlier assignments and thoughts remain in the setup correction history.</p>
        <button type="button" onClick={()=>setDraft({...empty,actor:String(scene.creatorSeat),question:scene.question,setting:scene.setting,required:scene.requiredCharacters.join("\n"),banned:scene.bannedCharacters.join("\n")})}>Load current setup for correction</button>
        {questionFields}{scene.mode === "played" && <><label>Required characters/categories<textarea value={draft.required} onChange={e=>change("required",e.target.value)} /></label><label>Banned characters/categories<textarea value={draft.banned} onChange={e=>change("banned",e.target.value)} /></label></>}
        <label>Setup correction reason<textarea value={draft.reason} onChange={e=>change("reason",e.target.value)} /></label>{review}
        <button type="button" onClick={()=>act("revise_setup",{seat:scene.creatorSeat,question:draft.question,setting:draft.setting,requiredCharacters:draft.required.split("\n").map(s=>s.trim()).filter(Boolean),bannedCharacters:draft.banned.split("\n").map(s=>s.trim()).filter(Boolean),reason:draft.reason,reviewedRules:draft.reviewed})}>Record setup correction and restart its phases</button>
      </details>}
      {phase === "cast" && <>
        <p>Choose to the creator's right, continuing right; creator chooses last. Required characters: {scene.requiredCharacters.join(", ") || "None"}. Banned: {scene.bannedCharacters.join(", ") || "None"}.</p>
        <label>Character or force<input value={draft.character} onChange={e=>change("character",e.target.value)} /></label>
        <label>Participation<select value={draft.role} onChange={e=>change("role",e.target.value)}><option value="main">Main character</option><option value="time">Time · a specified force/group</option><option value="background">Background character</option></select></label>
        <label>Fulfills required character/category<select value={draft.requiredCharacter} onChange={e=>change("requiredCharacter",e.target.value)}><option value="">No required assignment</option>{scene.requiredCharacters.filter(required=>!scene.cast.some(c=>c.requiredCharacter === required)).map(required=><option key={required}>{required}</option>)}</select></label>
        {review}<button type="button" onClick={()=>act("cast",{character:draft.character,role:draft.role,requiredCharacter:draft.requiredCharacter || null,reviewedRules:draft.reviewed})}>Assign character / role</button>
      </>}
      {phase === "thoughts" && <><p>Reveal a character thought without definitively answering the Question. Background characters also reveal a thought.</p>{text}<button type="button" onClick={()=>act("thought",{text:draft.text})}>Record opening thought</button></>}
      {phase === "play" && <>
        <p>Each player controls their own main character's choices and reactions. Beliefs and hearsay remain distinct from established events.</p>
        <label>Entry type<select value={draft.kind} onChange={e=>change("kind",e.target.value)}><option value="character_action">My character / Time force action</option><option value="character_fate">What happens to my character · eligible for Push</option><option value="world">Perceived world fact · eligible for Push</option><option value="secondary">Secondary character · eligible for Push</option><option value="belief">Character belief · not established fact</option><option value="hearsay">Hearsay · not established fact</option></select></label>
        {text}{draft.kind === "world" && <label>How does your character perceive/know this? Include their reaction in the narration.<textarea value={draft.perception} onChange={e=>change("perception",e.target.value)} /></label>}<button type="button" onClick={()=>act("narrate",{text:draft.text,entryKind:draft.kind,perception:draft.perception})}>Record play</button>
        {last && ["world","secondary","character_fate"].includes(last.kind) && <details><summary>Push the immediate narration</summary><p>{last.text}</p><p>Use the narration field above for a fixed alternative. Push cannot take over another player's main character or rewrite earlier accepted history.</p>
          <label className="check"><input type="checkbox" checked={draft.unseen} onChange={e=>change("unseen",e.target.checked)} />Unseen-fact special case reviewed</label>
          <label className="check"><input type="checkbox" checked={draft.knowledge} onChange={e=>change("knowledge",e.target.checked)} />Materially changes a character's established knowledge</label>
          {draft.knowledge && players.map(p=><label className="check" key={p.id}><input type="checkbox" checked={draft.affected.includes(p.seat)} onChange={e=>change("affected",e.target.checked ? [...draft.affected,p.seat] : draft.affected.filter(seat=>seat!==p.seat))} />Affects {p.name}'s knowledge</label>)}
          {review}<button type="button" onClick={()=>act("start_push",{text:draft.text,targetId:last.id,reviewedRules:draft.reviewed,unseenFact:draft.unseen,changesKnowledge:draft.knowledge,affectedSeats:draft.affected})}>Record alternative and start Push</button>
        </details>}
        <details><summary>Start a proactive Push / establish an unseen fact</summary><p>Use the narration field above as your fixed proposal. This can introduce a character perception, secondary-character material, what happens to a character, or an unseen fact. It cannot choose another player's decisions or reactions.</p><label>Proactive scope<select value={draft.scope} onChange={e=>change("scope",e.target.value)}><option value="character_perception">A character perceives something</option><option value="secondary">Secondary character</option><option value="character_fate">What happens to a character</option><option value="unseen">Relevant fact no character perceives</option></select></label><label className="check"><input type="checkbox" checked={draft.knowledge} onChange={e=>change("knowledge",e.target.checked)} />Declare a material revision to what characters already knew</label>{draft.knowledge && players.map(p=><label className="check" key={p.id}><input type="checkbox" checked={draft.affected.includes(p.seat)} onChange={e=>change("affected",e.target.checked ? [...draft.affected,p.seat] : draft.affected.filter(seat=>seat!==p.seat))} />Affects {p.name}'s prior knowledge</label>)}{review}<button type="button" onClick={()=>act("start_push",{text:draft.text,pushScope:draft.scope,unseenFact:draft.scope==="unseen",changesKnowledge:draft.knowledge,affectedSeats:draft.affected,reviewedRules:draft.reviewed})}>Start proactive Push</button></details>
        <details><summary>Propose Scene closure</summary>{answer}<label className="check"><input type="checkbox" checked={draft.moot} onChange={e=>change("moot",e.target.checked)} />Question is moot; use the explanation field above</label><button type="button" onClick={()=>act("request_close",{answer:draft.answer,moot:draft.moot,text:draft.text})}>Ask the table to confirm closure</button></details>
      </>}
      {scene?.push && <>
        <h4>Fixed Push proposals</h4><ol>{scene.push.proposals.map(p=><li key={p.id}>{name(p.seat)}: {p.text}{phase === "push_resolve" ? ` · ${scene.push.totals[p.id]} support` : ""}</li>)}</ol>
        {scene.push.changesKnowledge && <p>Declared knowledge revision affects: {scene.push.affectedSeats.map(name).join(", ")}. This is resolved by the Push vote, with no separate player veto.</p>}
      </>}
      {phase === "push_proposals" && <>{text}<button type="button" disabled={scene.push.proposals.some(p=>p.seat===actor)} onClick={()=>act("propose",{text:draft.text})}>Add my one fixed alternative</button>{review}<button type="button" onClick={()=>act("open_vote",{reviewedRules:draft.reviewed})}>Finish proposals · vote, or accept an unopposed Push</button></>}
      {phase === "push_votes" && <>
        <p>Ballots stay hidden until every player submits. Support up to two different proposals at strengths 1–5; empty support is the Fist of Solidarity (all ideas equally supported). Submitted: {scene.push.votedSeats.map(name).join(", ") || "Nobody"}.</p>
        {[false,true].map(second=><div key={String(second)}><label>{second ? "Second support" : "First support"}<select value={second ? draft.secondProposal : draft.proposal} onChange={e=>change(second ? "secondProposal" : "proposal",e.target.value)}><option value="">No directed support / Rock if both empty</option>{scene.push.proposals.map((p,i)=><option key={p.id} value={p.id}>{i+1}. {p.text}</option>)}</select></label><label>Strength<input type="number" min="1" max="5" value={second ? draft.secondStrength : draft.strength} onChange={e=>change(second ? "secondStrength" : "strength",Number(e.target.value))} /></label></div>)}
        <button type="button" onClick={()=>act("vote",{supports:[draft.proposal ? {proposalId:draft.proposal,strength:draft.strength} : null,draft.secondProposal ? {proposalId:draft.secondProposal,strength:draft.secondStrength} : null].filter(Boolean)})}>Submit sealed ballot</button>
      </>}
      {phase === "push_resolve" && <><p>Winning proposer: {name(winning.seat)}. {winning.text}</p><p>Highest support wins; ties use the proposer's position in Scene setup order (right of creator first). An unopposed proactive Push wins without voting.</p><label>Winner enacts the result<select value={draft.resolution} onChange={e=>change("resolution",e.target.value)}><option value="play">Play · resume with this result established</option><option value="narrate">Narrate · winner describes the result</option></select></label>{draft.resolution === "narrate" && text}<button type="button" onClick={()=>act("resolve_push",{proposalId:winning.id,resolutionMode:draft.resolution,text:draft.text})}>Enact winning result</button></>}
      {phase === "closure" && <><p>{scene.moot ? `Proposed moot result: ${scene.mootReason}` : `Proposed answer: ${scene.answer}`}</p><p>Confirmed: {scene.closureConfirmations.map(name).join(", ")}</p><button type="button" onClick={()=>act("confirm_close")}>Confirm answer / moot result</button><button type="button" onClick={()=>act("confirm_close",{agree:false})}>Continue Scene play</button></>}
      {phase === "tone" && <><p>Discuss Tone together. Record initial views, then the table's final decision. A disagreement is not automatically an ambiguous Scene; only an explicitly ambiguous decision takes the opposite Tone of its Event.</p>{tone}<button type="button" onClick={()=>act("tone",{tone:draft.tone})}>Record Tone view</button><ul>{players.map(p=><li key={p.id}>{p.name}: {scene.toneViews[String(p.seat)] || "Not discussed yet"}</li>)}</ul><label>Final table decision<select value={draft.tableTone} onChange={e=>change("tableTone",e.target.value)}><option value="">Use matching recorded views</option><option value="light">Light · table agrees</option><option value="dark">Dark · table agrees</option><option value="ambiguous">Scene is genuinely ambiguous · opposite Event Tone</option></select></label>{draft.tableTone && review}<button type="button" disabled={Object.keys(scene.toneViews).length!==players.length || Boolean(draft.tableTone && !draft.reviewed)} onClick={()=>act("complete",{tableTone:draft.tableTone || null,reviewedRules:draft.reviewed})}>Record final Tone and complete Scene</button></>}
      {phase === "complete" && <><p>{scene.moot ? `Moot: ${scene.mootReason}` : `Answer: ${scene.answer}`}</p><p>Tone: {scene.tone} · {scene.toneBasis}</p>
        {!correcting ? <button type="button" onClick={()=>{setCorrecting(true);setDraft({...empty,question:scene.question,setting:scene.setting,answer:scene.answer,tone:scene.tone,moot:scene.moot,text:scene.mootReason})}}>Record an explicit Scene correction</button> : <>{questionFields}{answer}<label className="check"><input type="checkbox" checked={draft.moot} onChange={e=>change("moot",e.target.checked)} />Correct the result to a moot Question</label>{draft.moot && text}{tone}<label>Correction reason<textarea value={draft.reason} onChange={e=>change("reason",e.target.value)} /></label>{review}<button type="button" onClick={()=>act("correct",{question:draft.question,setting:draft.setting,answer:draft.answer,moot:draft.moot,text:draft.text,tone:draft.tone,reason:draft.reason,reviewedRules:draft.reviewed})}>Save Scene correction with history</button></>}
      </>}
    </fieldset>
    {dirty && <button type="button" disabled={saving} onClick={()=>{setDraft(empty);setCorrecting(false)}}>Discard Scene input</button>}
    {saving && <p role="status">Saving Scene…</p>}
    {scene && <details><summary>Cast, thoughts, and Scene record</summary><ul>{scene.cast.map(c=><li key={c.seat}>{name(c.seat)} · {c.character} · {c.role}{c.requiredCharacter ? ` · fulfills ${c.requiredCharacter}` : ""}</li>)}</ul>{[...scene.thoughts,...scene.transcript].map(item=><p key={item.id}><strong>{name(item.seat)} · {item.kind.replaceAll("_"," ")}:</strong> {item.text}{item.perception ? ` · Perceived/known through: ${item.perception}` : ""}{scene.pushes.some(push=>push.targetId===item.id && push.winnerId) ? " [Contested narration; use the recorded Push result.]" : ""}</p>)}</details>}
    {(scene?.setupHistory?.length || 0) > 0 && <details><summary>Earlier setup corrections</summary>{scene.setupHistory.map((item,i)=><div key={i}><p>{item.reason}</p><p>{item.question} · {item.setting}</p><p>Earlier cast: {item.cast.map(c=>`${name(c.seat)}: ${c.character}`).join(", ")}</p>{item.thoughts.map(thought=><p key={thought.id}>{name(thought.seat)} · thought: {thought.text}</p>)}</div>)}</details>}
  </section>;
}
