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
  const [paletteYes, setPaletteYes] = useState("");
  const [paletteNo, setPaletteNo] = useState("");
  const [selected, setSelected] = useState([]);
  const submitting = useRef(false);
  const dirty = Boolean(text || paletteYes || paletteNo || selected.length);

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

  async function act(action) {
    if (!flow || submitting.current || blocked) return;
    submitting.current = true;
    setSaving(true); onBusy(true); setError("");
    try {
      const saved = await actOnFlow(game.id, { action, expectedRevision:flow.revision, text,
        cardIds:selected, paletteYes, paletteNo });
      setFlow(saved); onState(saved);
      setText(""); setSelected([]); setPaletteYes(""); setPaletteNo("");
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

  return <div className="game-flow">
    <div className="turn-owner"><small>Round {state.roundNumber} · Lens: {lens?.name}</small>
      <div><span>{active?.name.slice(0,1)}</span><strong>{active?.name}</strong></div>
      <p>{active?.controller === "ai" ? "AI seat · enter this seat’s actions manually" : "Human seat"}</p>
    </div>
    <div className="steps">{steps.map(([key,label,description],i) => <div key={key} className={`flow-step ${i === stepIndex ? 'active' : i < stepIndex ? 'done' : ''}`} aria-current={i === stepIndex ? 'step' : undefined}>
      <span>{i < stepIndex ? '✓' : i+1}</span><div><strong>{label}</strong><p>{description}</p></div>
    </div>)}</div>
    {error && <div className="flow-error" role="alert"><p>{error}</p><button type="button" disabled={disabled} onClick={() => setAttempt(attempt + 1)}>Reload game flow</button></div>}
    <form className="flow-controls" onSubmit={event => {
      event.preventDefault();
      act(state.step === "setup" ? "start" : state.step === "declare_focus" ? "set_focus" : state.step === "choose_legacy" ? "set_legacy" : "advance");
    }}>
      <fieldset disabled={disabled}>
        {state.step === "setup" && <>
          <h3>Prepare your history</h3>
          <p>Add at least two Periods as starting and ending bookends. Add any initial Events and Scenes before starting rounds.</p>
          <label>Palette: include<textarea value={paletteYes} onChange={e => setPaletteYes(e.target.value)} maxLength={10000} placeholder="Elements the table wants to include" /></label>
          <label>Palette: exclude<textarea value={paletteNo} onChange={e => setPaletteNo(e.target.value)} maxLength={10000} placeholder="Elements the table wants to exclude" /></label>
          <button type="submit" disabled={cards.filter(c => c.type === 'Period').length < 2}>Start rounds</button>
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
        {dirty && <button type="button" onClick={() => {setText("");setSelected([]);setPaletteYes("");setPaletteNo("");}}>Discard flow input</button>}
      </fieldset>
      {saving && <p role="status">Saving game flow…</p>}
    </form>
    <button className="undo-flow" disabled={disabled || !flow.canUndo || dirty} onClick={() => act("undo")}>Undo last flow action</button>
    <p className="flow-note">Undo changes turn progress. Saved cards remain on the timeline.</p>
    <details className="flow-context"><summary>Palette and Legacies</summary>
      <p>Include: {state.paletteYes || "None specified"}</p><p>Exclude: {state.paletteNo || "None specified"}</p>
      <ul>{state.legacies.map(legacy => <li key={legacy}>{legacy}</li>)}</ul>
    </details>
    <details className="flow-log"><summary>Recent game actions</summary>
      <ol>{flow.recentActions.map(action => <li key={action.revision}>Round {action.roundNumber} · {game.players.find(p => p.seat === action.activeSeat)?.name}: {labels[action.kind]}
        {action.payload.text && <span> — {action.payload.text}</span>}
        {action.payload.cardIds?.map(id => <span key={id}> — {cards.find(c => c.id === id)?.title || "Card"}</span>)}
      </li>)}</ol>
    </details>
  </div>;
}
