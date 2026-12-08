export default function LegacyControls({ state, players, cards, text, setText, selected, setSelected,
  legacyChoice, setLegacyChoice, seat, setSeat, act }) {
  const name = seat => players.find(p => p.seat === seat)?.name || "Unknown player";
  const active = state.legacyRecords.filter(item => item.status === "active");
  const owned = active.find(item => item.ownerSeat === state.activeSeat);
  const pending = state.legacyRecords.find(item => item.id === state.pendingLegacyId);
  const recipients = players.filter(p => p.seat !== state.pendingLegacyOwnerSeat);
  const recipient = recipients.find(p => p.seat === Number(seat)) || recipients[0];
  const displaced = active.find(item => item.ownerSeat === recipient?.seat);

  if (state.step === "choose_legacy") return <>
    <h3>Retain or replace your Legacy</h3>
    {owned && <><p>{name(state.activeSeat)} owns <strong>{owned.subject}</strong>.</p>
      <button type="button" onClick={() => act("keep_legacy")}>Keep my Legacy</button></>}
    <label>New Legacy subject<input required maxLength={2000} value={text} onChange={e => setText(e.target.value)} /></label>
    <p>Name something specific that appeared in this Focus. Cite its appearances below. The table reviews whether the subject appeared; a citation does not establish new fiction.</p>
    <div className="contribution-list">{cards.filter(c => state.roundCardIds.includes(c.id)).map(card => <label key={card.id}>
      <input type="checkbox" checked={selected.includes(card.id)} onChange={e => setSelected(current => e.target.checked ? [...current,card.id] : current.filter(id => id !== card.id))} />
      <span>{card.type}: {card.title}</span>
    </label>)}</div>
    <button type="submit" disabled={!text.trim() || !selected.length}>{owned ? "Replace my Legacy" : "Designate my Legacy"}</button>
    {owned && <p>Replacing removes active Legacy status, leaving the subject and its history intact. Other players may preserve it before exploration.</p>}
  </>;

  if (state.step === "preserve_legacy") return <>
    <h3>Preserve a discarded Legacy?</h3>
    <p><strong>{pending?.subject}</strong> was discarded by {name(state.pendingLegacyOwnerSeat)}. Another player may retain it by replacing their own Legacy.</p>
    <label>Preserving player<select value={recipient?.seat || ""} onChange={e => setSeat(e.target.value)}>
      {recipients.map(p => <option key={p.id} value={p.seat}>{p.name}</option>)}
    </select></label>
    <p>{displaced ? `${recipient.name} would discard “${displaced.subject}”; the table can preserve that Legacy next.` : `${recipient?.name} has no active Legacy to replace.`}</p>
    <button type="submit">Preserve this Legacy</button>
    <button type="button" onClick={() => act("finish_replacement")}>Leave it inactive and continue</button>
  </>;

  if (state.step === "select_legacy") return <>
    <h3>Choose a Legacy to explore</h3>
    <p>Choose any active Legacy, including another player's or one from an earlier round. It can differ from the Legacy just designated. The previous Focus does not constrain this exploration.</p>
    <label>Exploration Legacy<select required value={active.some(item => item.id === legacyChoice) ? legacyChoice : active[0]?.id || ""} onChange={e => setLegacyChoice(e.target.value)}>
      {!active.length && <option value="">Assign a saved Legacy below first</option>}
      {active.map(item => <option key={item.id} value={item.id}>{item.subject} · {name(item.ownerSeat)}</option>)}
    </select></label>
    <button type="submit" disabled={!active.length}>Explore selected Legacy</button>
  </>;
  return null;
}
