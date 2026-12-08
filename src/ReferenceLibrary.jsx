import {useEffect,useState} from 'react';
import {listReferenceDecks,getReferenceDeck} from './api/games.js';

export default function ReferenceLibrary() {
  const [open,setOpen]=useState(false);
  const [decks,setDecks]=useState([]);
  const [id,setId]=useState('');
  const [deck,setDeck]=useState(null);
  const [query,setQuery]=useState('');
  const [kind,setKind]=useState('');
  const [error,setError]=useState('');
  useEffect(()=>{if(!open)return;let active=true;listReferenceDecks().then(items=>{if(active){setDecks(items);setId(current=>current||items[0]?.id||'')}}).catch(error=>{if(active)setError(error.message)});return()=>{active=false}},[open]);
  useEffect(()=>{if(!open||!id)return;let active=true;setError('');setDeck(null);getReferenceDeck(id,query,kind).then(value=>{if(active)setDeck(value)}).catch(error=>{if(active)setError(error.message)});return()=>{active=false}},[open,id,query,kind]);
  return <details className="reference-library" onToggle={event=>{if(event.target===event.currentTarget)setOpen(event.currentTarget.open)}}><summary>Reference library · Magical Girl / Godborn</summary>
    <p>Read-only source material. Browsing these cards does not add them to your history, establish facts in a new game, or resume the source's recorded turn.</p>
    {error && <p role="alert">{error}</p>}
    {open && <><label>Reference deck<select value={id} onChange={e=>setId(e.target.value)}>{decks.map(item=><option key={item.id} value={item.id}>{item.title} · {item.cardCount} cards</option>)}</select></label>
      <label>Search source cards<input value={query} maxLength={200} onChange={e=>setQuery(e.target.value)} placeholder="Title, body, or author" onKeyDown={e=>{if(e.key==="Enter")e.preventDefault()}} /></label>
      <label>Card type<select value={kind} onChange={e=>setKind(e.target.value)}><option value="">All types</option>{['Period','Event','Scene'].map(type=><option key={type}>{type}</option>)}</select></label>
      {!deck&&!error&&<p>Loading source cards…</p>}
      {deck && <>
        <h3>{deck.title}</h3><p><strong>Source Big Picture:</strong> {deck.bigPicture}</p><p><a href={deck.sourceUrl} target="_blank" rel="noreferrer">Open original source</a> · {deck.matchedCards} of {deck.totalCards} cards</p>
        <details><summary>Source Palette and import notes</summary><p>Yes: {deck.palette.yes.join('; ')}</p><p>No: {deck.palette.no.join('; ')}</p><ul>{deck.issues.map((issue,i)=><li key={i}>{issue}</li>)}</ul><p>{deck.importPolicy}</p></details>
        <div className="reference-cards">{deck.cards.map(card=><details className={`reference-card reference-${card.kind.toLowerCase()}`} key={card.id}><summary>{card.kind}{card.bookend ? ` · ${card.bookend} bookend` : ''}: {card.title} · {card.rawTone}</summary>
          <p>Contributor: {card.author || 'Not recorded'} · source lines {card.sourceLineStart}–{card.sourceLineEnd}</p>
          {card.parentId && <p>Inside: {deck.cards.find(parent=>parent.id===card.parentId)?.title || 'Parent is outside this search result'}</p>}
          <p className="reference-body">{card.body}</p>{card.issues.map((issue,i)=><p className="reference-note" key={i}>{issue}</p>)}
        </details>)}</div>
        <details><summary>Recorded table notes / play order · not an active session</summary><p className="reference-body">{deck.recordedTableNotes}</p></details>
      </>}
    </>}
  </details>;
}
