import { useEffect, useRef, useState } from "react";
import { actOnFlow, getFlow } from "./api/games.js";

const steps = [
  ["declare_focus", "Declare focus", "Name the thread for this round."],
  ["lens_creates", "Lens creates", "Add one card, or two nested cards, then select your contribution below."],
  ["table_creates", "Table creates", "Each other seat adds one card in order."],
  ["lens_finishes", "Lens finishes", "The Lens adds one final card."],
  ["choose_legacy", "Choose legacy", "The seat to the Lens’s right chooses a thread to keep exploring."],
  ["explore_legacy", "Explore legacy", "Add an Event or Scene exploring the chosen Legacy."],
];
const labels = {start:"Started rounds",set_focus:"Declared Focus",advance:"Recorded contribution",set_legacy:"Chose Legacy",finish:"Finished history",undo:"Undid flow action"};

export default function GameFlow({ game, cards, blocked, onState, onBusy, onDirty }) {
  const [flow, setFlow] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [text, setText] = useState("");
  const [seat, setSeat] = useState("");
  const [paletteKind, setPaletteKind] = useState("yes");
  const [startId, setStartId] = useState("");
  const [endId, setEndId] = useState("");
  const [selected, setSelected] = useState([]);
  const submitting = useRef(false);
  const dirty = Boolean(text || seat || startId || endId || selected.length);

  useEffect(() => { onDirty(dirty); }, [dirty, onDirty]);
  useEffect(() => {
    let active = true;
    setLoading(true); onBusy(true); setError("");
    getFlow(game.id).then(saved => {
      if (active) { setFlow(saved); onState(saved); }
    }).catch(error => { if (active) setError(error.message); })
      .finally(() => { if (active) { setLoading(false); onBusy(false); } });
    return () => { active = false; };
  }, [game.id, attempt, onState, onBusy]);

  async function act(action, extra = {}) {
    if (!flow || submitting.current || blocked) return;
    submitting.current = true;
    setSaving(true); onBusy(true); setError("");
    try {
      const saved = await actOnFlow(game.id, { action, expectedRevision:flow.revision, text,
        cardIds:selected, ...extra });
      setFlow(saved); onState(saved);
      setText(""); setSelected([]); setSeat(""); setStartId(""); setEndId("");
    } catch (error) {
      setError(error.message);
      if (error.status === 409) {
        try { const saved = await getFlow(game.id); setFlow(saved); onState(saved); setSelected([]); }
        catch { /* Keep the original conflict and allow a reload. */ }
      }
    } finally {
      submitting.current = false; setSaving(false); onBusy(false);
    }
  }

  if (loading) return <p role="status">Loading game flow…</p>;
  if (!flow) return <div><p role="alert">{error}</p><button onClick={() => setAttempt(attempt + 1)}>Retry game flow</button></div>;
  const state = flow.state;
  const active = game.players.find(p => p.seat === state.activeSeat);
  const lens = game.players.find(p => p.seat === state.lensSeat);
  const stepIndex = steps.findIndex(([key]) => key === state.step);
  const contribution = ["lens_creates","table_creates","lens_finishes","explore_legacy"].includes(state.step);
  const candidates = cards.filter(card => !state.existingCardIds.includes(card.id) && !state.usedCardIds.includes(card.id)
    && (state.step !== "explore_legacy" || ["Event","Scene"].includes(card.type)));
  const disabled = saving || blocked;
  const periods = cards.filter(c => c.type === "Period").sort((a,b) => a.position - b.position);
  const availableSeats = game.players.filter(p => state.setupPhase === "palette" ? !state.paletteParticipants.includes(p.seat) : state.setupPhase === "first_pass" ? !state.firstPassCards[String(p.seat)] : true);
  const chosenSeat = availableSeats.some(p => p.seat === Number(seat)) ? Number(seat) : availableSeats[0]?.seat;
  const playerChoice = <label>Player<select value={chosenSeat || ""} onChange={e => setSeat(e.target.value)}>{availableSeats.map(p => <option key={p.id} value={p.seat}>{p.name}</option>)}</select></label>;
  const bookendChoice = <>
    <label>Starting Period<select value={startId} required onChange={e => setStartId(e.target.value)}><option value="">Choose earliest Period</option>{periods.map(p => <option key={p.id} value={p.id}>{p.title}</option>)}</select></label>
    <label>Ending Period<select value={endId} required onChange={e => setEndId(e.target.value)}><option value="">Choose latest Period</option>{periods.map(p => <option key={p.id} value={p.id}>{p.title}</option>)}</select></label>
  </>;

  return <div className="game-flow">
    <div className="turn-owner"><small>{state.step === "setup" ? "History setup · any player order" : `Round ${state.roundNumber} · Lens: ${lens?.name}`}</small>
      <div><span>{state.step === "setup" ? "M" : active?.name.slice(0,1)}</span><strong>{state.step === "setup" ? "Prepare your table" : active?.name}</strong></div>
      <p>{active?.controller === "ai" ? "AI seat · enter this seat’s actions manually" : "Human seat"}</p>
    </div>
    <div className="steps">{(state.step === "setup" ? [["bookends","Bookends","Describe the beginning and ending."],["palette","Palette","One entry or decline per player, per pass."],["first_pass","First Pass","One Period or Event per player."],["choose_lens","Choose first Lens","Select the starting player."]] : steps).map(([key,label,description],i) => <div key={key} className={`flow-step ${key === (state.step === "setup" ? state.setupPhase : state.step) ? 'active' : state.step !== "setup" && i < stepIndex ? 'done' : ''}`} aria-current={key === (state.step === "setup" ? state.setupPhase : state.step) ? 'step' : undefined}>
      <span>{i < stepIndex ? '✓' : i+1}</span><div><strong>{label}</strong><p>{description}</p></div>
    </div>)}</div>
    {error && <div className="flow-error" role="alert"><p>{error}</p><button type="button" disabled={disabled} onClick={() => setAttempt(attempt + 1)}>Reload game flow</button></div>}
    <form className="flow-controls" onSubmit={event => {
      event.preventDefault();
      if (state.step === "setup") {
        const action = {bookends:"set_bookends",palette:"palette_entry",first_pass:"first_pass",choose_lens:"start"}[state.setupPhase];
        act(action, {seat:chosenSeat, paletteKind, ...(state.setupPhase === "bookends" ? {cardIds:[startId,endId]} : {})});
      } else act(state.step === "declare_focus" ? "set_focus" : state.step === "choose_legacy" ? "set_legacy" : "advance");
    }}>
      <fieldset disabled={disabled}>
        {state.step !== "setup" && !state.startingPeriodId && <><h3>Existing history: designate bounds</h3><p>Your saved turns remain intact. Choose the earliest and latest Periods to enable bounded chronology.</p>{bookendChoice}<button type="button" disabled={!startId || !endId || startId === endId} onClick={() => act("set_bookends", {cardIds:[startId,endId]})}>Save bookends</button></>}
        {state.step === "setup" && <>
          {state.setupPhase === "bookends" && <><h3>Designate bookends</h3><p>Create the earliest and latest Periods, save a description and Tone for each, then choose them below. Later Periods must fit between them.</p>{bookendChoice}<button type="submit" disabled={!startId || !endId || startId === endId}>Save bookends</button></>}
          {state.setupPhase === "palette" && <><h3>Palette · pass {state.palettePass}</h3><p>Each player adds one Yes/No ingredient or declines. Another pass happens only if everyone adds an entry.</p>{playerChoice}<label>Permission<select value={paletteKind} onChange={e => setPaletteKind(e.target.value)}><option value="yes">Yes · may include</option><option value="no">No · prohibited</option></select></label><label>Ingredient<textarea required maxLength={2000} value={text} onChange={e => setText(e.target.value)} /></label><button type="submit">Add ingredient</button><button type="button" onClick={() => act("palette_decline", {seat:chosenSeat})}>Decline this pass</button><p>Participated: {state.paletteParticipants.map(s => game.players.find(p => p.seat === s)?.name).join(", ") || "Nobody yet"}</p></>}
          {state.setupPhase === "first_pass" && <><h3>First Pass</h3><p>Choose a player, create and save one Period or Event, then record it here. Scenes are not allowed.</p>{playerChoice}{candidates.filter(c => c.type !== "Scene").map(c => <label key={c.id}><input type="radio" name="first-pass-card" checked={selected[0] === c.id} onChange={() => setSelected([c.id])} />{c.type}: {c.title}</label>)}<button type="submit" disabled={selected.length !== 1 || !cards.some(c => c.id === selected[0] && (c.summary?.trim() || c.body?.trim()))}>Record First Pass</button><p>Completed: {Object.keys(state.firstPassCards).map(s => game.players.find(p => p.seat === Number(s))?.name).join(", ") || "Nobody yet"}</p></>}
          {state.setupPhase === "choose_lens" && <><h3>Choose first Lens</h3>{playerChoice}<button type="submit">Start rounds</button></>}
        </>}
        {state.step === "declare_focus" && <>
          <label>Round Focus<textarea required maxLength={2000} value={text} onChange={e => setText(e.target.value)} /></label>
          <button type="submit">Declare Focus</button>
          <button type="button" disabled={dirty} onClick={() => act("finish")}>Finish history</button>
        </>}
        {state.step === "choose_legacy" && <>
          <label>Legacy<input required maxLength={2000} list="saved-legacies" value={text} onChange={e => setText(e.target.value)} /></label>
          <datalist id="saved-legacies">{state.legacies.map(legacy => <option key={legacy} value={legacy} />)}</datalist>
          <button type="submit">Choose Legacy</button>
        </>}
        {contribution && <>
          <h3>{steps[stepIndex][1]}</h3><p>{steps[stepIndex][2]}</p>
          {state.step === "explore_legacy" && <p>Legacy: {state.legacy}</p>}
          {candidates.length === 0 ? <p>Add a new {state.step === "explore_legacy" ? "Event or Scene" : "card"} using the timeline inspector.</p> :
            <div className="contribution-list">{candidates.map(card => <label key={card.id}>
              <input type="checkbox" checked={selected.includes(card.id)} onChange={e => setSelected(current => e.target.checked ? [...current,card.id] : current.filter(id => id !== card.id))} />
              <span>{card.type}: {card.title}</span>
            </label>)}</div>}
          <button type="submit" disabled={selected.length < 1 || selected.length > (state.step === "lens_creates" ? 2 : 1)}>Complete contribution</button>
        </>}
        {state.step === "complete" && <p role="status">History complete. Your cards and game flow are saved.</p>}
        {dirty && <button type="button" onClick={() => {setText("");setSelected([]);setSeat("");setStartId("");setEndId("");}}>Discard flow input</button>}
      </fieldset>
      {saving && <p role="status">Saving game flow…</p>}
    </form>
    <button className="undo-flow" disabled={disabled || !flow.canUndo || dirty} onClick={() => act("undo")}>Undo last flow action</button>
    <p className="flow-note">Undo changes turn progress. Saved cards remain on the timeline.</p>
    <details className="flow-context"><summary>Palette and Legacies</summary>
      <p>Include: {state.paletteYes || "None specified"}</p><p>Exclude: {state.paletteNo || "None specified"}</p>
      <ul>{state.paletteEntries.map((entry,i) => <li key={i}>Pass {entry.passNumber} · {game.players.find(p => p.seat === entry.seat)?.name} · {entry.kind}: {entry.text}</li>)}</ul>
      <ul>{state.legacies.map(legacy => <li key={legacy}>{legacy}</li>)}</ul>
    </details>
    <details className="flow-log"><summary>Recent game actions</summary>
      <ol>{flow.recentActions.map(action => <li key={action.revision}>Round {action.roundNumber} · {game.players.find(p => p.seat === (action.payload.seat || action.activeSeat))?.name}: {labels[action.kind] || ({set_bookends:"Designated bookends",palette_entry:"Added Palette ingredient",palette_decline:"Declined Palette pass",first_pass:"Recorded First Pass"})[action.kind]}
        {action.payload.text && <span> — {action.payload.text}</span>}
        {action.payload.cardIds?.map(id => <span key={id}> — {cards.find(c => c.id === id)?.title || "Card"}</span>)}
      </li>)}</ol>
    </details>
  </div>;
}
