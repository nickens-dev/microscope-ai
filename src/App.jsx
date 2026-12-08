import GameFlow from "./GameFlow.jsx";
import ScenePanel from "./ScenePanel.jsx";
import CardHistory from "./CardHistory.jsx";
import SetupOracle from "./SetupOracle.jsx";
import ReferenceLibrary from "./ReferenceLibrary.jsx";
import { useEffect, useMemo, useRef, useState } from 'react'
import { createCard, createGame, deleteGame, getGame, listCards, listGames, updateCard } from "./api/games.js";

const initialPlayers = [
  { id: 1, name: 'Quinn', kind: 'Human', prompt: 'Curious, grounded, interested in human consequences.' },
  { id: 2, name: 'Mara', kind: 'AI', prompt: 'A tragic historian. Finds costs hidden inside progress.' },
  { id: 3, name: 'Ivo', kind: 'AI', prompt: 'A bold myth-maker. Introduces strange but coherent reversals.' },
]

function SavedGames({ onResume, disabled }) {
  const [games, setGames] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [confirmId, setConfirmId] = useState(null);
  const [deletingId, setDeletingId] = useState(null);
  const [deleteError, setDeleteError] = useState("");
  const [notice, setNotice] = useState("");
  const deleting = useRef(false);

  async function removeHistory(game) {
    if (deleting.current) return;
    deleting.current = true;
    setDeletingId(game.id);
    setDeleteError("");
    setNotice("");
    try {
      await deleteGame(game.id);
      setGames(current => current.filter(saved => saved.id !== game.id));
      setConfirmId(null);
      setNotice(`Deleted “${game.title}”.`);
    } catch (error) {
      setDeleteError(error.message);
    } finally {
      deleting.current = false;
      setDeletingId(null);
    }
  }

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    listGames().then(games => {
      if (active) setGames(games);
    }).catch(error => {
      if (active) setError(error.message);
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [attempt]);

  return <section className="saved-games" aria-label="Saved histories" aria-busy={loading}>
    <h2>Resume a history</h2>
    <p className="save-note">Resume your saved setup, timeline cards, Focus, and turn progress.</p>
    {notice && <p role="status">{notice}</p>}
    {deleteError && <p className="setup-error" role="alert">Could not delete history: {deleteError}</p>}
    {loading ? <p role="status">Loading saved histories…</p> : error ? <>
      <p role="alert">{error}</p>
      <button type="button" disabled={disabled} onClick={() => setAttempt(attempt + 1)}>Retry saved histories</button>
    </> : games.length === 0 ? <p>No saved histories yet. Create your first one below.</p> :
      <ul>{games.map(game => <li key={game.id}>
        <div className="saved-game-row">
        <button className="resume-history" type="button" disabled={disabled || deletingId !== null} onClick={() => onResume(game.id)}>
          <strong>{game.title}</strong>
          <span>{game.players.length} players · {game.status} · {new Date(game.updatedAt).toLocaleDateString()}</span>
        </button>
        <button className="delete-history" type="button" aria-label={`Delete ${game.title}`} disabled={disabled || deletingId !== null} onClick={() => {
          setConfirmId(game.id); setDeleteError(""); setNotice("");
        }}>Delete</button>
        </div>
        {confirmId === game.id && <div className="delete-confirmation" role="group" aria-label={`Confirm deletion of ${game.title}`}>
          <p>Delete “{game.title}” and all its cards and players? This cannot be undone.</p>
          <div className="delete-actions">
            <button className="delete-history" type="button" disabled={disabled || deletingId !== null} onClick={() => removeHistory(game)}>{deletingId === game.id ? "Deleting…" : "Delete permanently"}</button>
            <button type="button" disabled={disabled || deletingId !== null} onClick={() => { setConfirmId(null); setDeleteError(""); }}>Cancel</button>
          </div>
        </div>}
      </li>)}</ul>}
  </section>;
}

function updateGameUrl(id) {
  const url = new URL(window.location.href);
  if (id) url.searchParams.set("game", id);
  else url.searchParams.delete("game");
  window.history.replaceState(null, "", url);
}

function Setup({ players, setPlayers, title, setTitle, bigPicture, setBigPicture, onStart, isCreating, error, onResume }) {
  const update = (id, key, value) => setPlayers(players.map(p => p.id === id ? { ...p, [key]: value } : p))
  const addPlayer = () => setPlayers([...players, { id: Date.now(), name: `Player ${players.length + 1}`, kind: 'Human', prompt: '' }])
  return <main className="setup-shell">
    <section className="setup-copy">
      <div className="brand"><span className="brand-mark">M</span> MICROSCOPE <em>AI</em></div>
      <p className="eyebrow">A history engine for humans and agents</p>
      <svg className="history-moon" viewBox="0 0 480 480" role="img" aria-labelledby="history-moon-title">
        <title id="history-moon-title">A thin gold crescent surrounding three histories branching downward</title>
        <defs>
          <mask id="history-moon-crescent" maskUnits="userSpaceOnUse" x="0" y="0" width="480" height="480">
            <rect width="480" height="480" fill="black" />
            <circle cx="240" cy="240" r="204" fill="white" />
            <circle cx="264.086716" cy="240" r="193.086716" fill="black" />
          </mask>
        </defs>
        <circle cx="240" cy="240" r="204" fill="currentColor" mask="url(#history-moon-crescent)" />
        <g fill="none" stroke="currentColor" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round">
          <path d="M160 158V188M140 220V188H180V220 M240 158V188M220 220V188H260V220 M320 158V188M300 220V188H340V220" />
          <path d="M140 240V268H122V305 M180 240V278H193V318 M220 240V263H235V299 M260 240V279H272V327 M300 240V266H312V306 M340 240V275H358V318" />
        </g>
        <g fill="currentColor">
          <circle cx="160" cy="146" r="13" />
          <rect x="228" y="134" width="24" height="24" rx="2" />
          <path d="M320 130L336 146L320 162L304 146Z" />
          <rect x="130" y="220" width="20" height="20" rx="2" />
          <circle cx="180" cy="230" r="10" />
          <path d="M220 217L233 230L220 243L207 230Z" />
          <path d="M260 219L272 240H248Z" />
          <circle cx="300" cy="230" r="10" />
          <rect x="330" y="220" width="20" height="20" rx="2" />
          <circle cx="122" cy="313" r="8" />
          <path d="M193 316L204 335H182Z" />
          <rect x="227" y="299" width="16" height="16" rx="1" />
          <path d="M272 326L283 337L272 348L261 337Z" />
          <path d="M312 304L323 323H301Z" />
          <circle cx="358" cy="326" r="8" />
        </g>
      </svg>
      <p className="lede">Configure your table, then let the game guide each Lens, card, and scene without deciding the history for you.</p>
      <div className="rule-strip"><span>NO GM</span><span>NON-LINEAR</span><span>2–5 PLAYERS</span></div>
    </section>
    <form className="setup-panel" onSubmit={onStart} aria-busy={isCreating}>
      {error && <p className="setup-error" role="alert">{error}</p>}
      <SavedGames onResume={onResume} disabled={isCreating} />
      <SetupOracle onBigPicture={setBigPicture} hasBigPicture={Boolean(bigPicture)} disabled={isCreating} />
      <ReferenceLibrary />
      <fieldset className="setup-fields" disabled={isCreating}>
      <div className="history-fields">
        <label htmlFor="history-title">History title</label>
        <input id="history-title" value={title} onChange={e => setTitle(e.target.value)} required maxLength={200} />
        <label htmlFor="big-picture">Big picture</label>
        <textarea id="big-picture" value={bigPicture} onChange={e => setBigPicture(e.target.value)} required placeholder="What is this history about?" />
      </div>
      <div className="panel-heading"><div><small>NEW HISTORY</small><h2>Who is at the table?</h2></div><span className="count">{players.length}/5</span></div>
      <div className="players">
        {players.map((p, index) => <article className="player-row" key={p.id}>
          <span className="seat">{String(index + 1).padStart(2, '0')}</span>
          <div className="player-fields">
            <input required maxLength={100} aria-label={`Player ${index + 1} name`} value={p.name} onChange={e => update(p.id, 'name', e.target.value)} />
            <div className="kind-switch">
              {['Human','AI'].map(k => <button type="button" aria-pressed={p.kind === k} className={p.kind === k ? 'active' : ''} onClick={() => update(p.id, 'kind', k)} key={k}>{k}</button>)}
            </div>
            {p.kind === 'AI' && <textarea required aria-label={`${p.name} characteristics`} value={p.prompt} onChange={e => update(p.id, 'prompt', e.target.value)} placeholder="Voice, interests, boundaries, creative instincts…" />}
          </div>
          {players.length > 2 && <button type="button" className="remove" aria-label={`Remove ${p.name}`} onClick={() => setPlayers(players.filter(x => x.id !== p.id))}>×</button>}
        </article>)}
      </div>
      {players.length < 5 && <button type="button" className="add-player" onClick={addPlayer}>+ Add a seat</button>}
      <button type="submit" className="primary">{isCreating ? "Creating history…" : "Begin history"} <span aria-hidden="true">→</span></button>
      </fieldset>
      <p className="privacy">AI seats are profiles only in this prototype. Model and RAG connections come next.</p>
    </form>
  </main>
}

function CardTile({ card, selected, onClick }) {
  return <button className={`card-tile ${card.type.toLowerCase()} ${card.tone} ${selected ? 'selected' : ''}`} onClick={onClick}>
    <span className="card-meta">{card.type} · {card.tone}</span><strong>{card.title}</strong><p>{card.summary}</p>
  </button>
}

function cardContent(card) {
  return { title: card.title, summary: card.summary, body: card.body, notes: card.notes, tone: card.tone };
}

function CardEditor({ card, gameId, onSaved, onDirty, onBusy, blocked, completedScene }) {
  const [draft, setDraft] = useState(() => cardContent(card));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [correctionReason, setCorrectionReason] = useState("");
  const savingRef = useRef(false);
  const dirty = JSON.stringify(draft) !== JSON.stringify(cardContent(card));

  function change(field, value) {
    const next = { ...draft, [field]: value };
    setDraft(next);
    setNotice("");
    onDirty(JSON.stringify(next) !== JSON.stringify(cardContent(card)));
  }

  async function save(event) {
    event.preventDefault();
    if (savingRef.current || !dirty) return;
    if (!draft.title.trim()) { setError("Enter a card title."); return; }
    savingRef.current = true;
    setSaving(true);
    onBusy(true);
    setError("");
    setNotice("");
    try {
      const saved = await updateCard(gameId, card.id, { ...draft, title: draft.title.trim(), expectedRevision:card.revision, correctionReason });
      onSaved(saved);
      setDraft(cardContent(saved));
      onDirty(false);
      setNotice("Card saved.");
      setCorrectionReason("");
    } catch (error) {
      setError(error.message);
    } finally {
      savingRef.current = false;
      setSaving(false);
      onBusy(false);
    }
  }

  return <form className="card-editor" onSubmit={save}>
    <fieldset disabled={saving || blocked}>
      <label>Card title<input required maxLength={200} value={draft.title} onChange={e => change('title', e.target.value)} /></label>
      <label>Summary<textarea disabled={completedScene} value={draft.summary} onChange={e => change('summary', e.target.value)} /></label>
      <label>Tone<select disabled={completedScene} value={draft.tone} onChange={e => change('tone', e.target.value)}><option value="light">Light</option><option value="dark">Dark</option></select></label>
      <label>Card details<textarea disabled={completedScene} value={draft.body} onChange={e => change('body', e.target.value)} /></label>
      {completedScene && <p>Use the Scene correction controls below to change its recorded result or Tone.</p>}
      <label>Thread notes<textarea value={draft.notes} onChange={e => change('notes', e.target.value)} /></label>
      {card.accepted && <><p>This card has accepted history. Changes are recorded as corrections; prior accepted content remains available below.</p><label>Correction reason<textarea required maxLength={2000} value={correctionReason} onChange={e=>setCorrectionReason(e.target.value)} /></label></>}
      <div className="card-editor-actions">
        <button type="submit" disabled={!dirty}>{saving ? "Saving…" : "Save card"}</button>
      </div>
    </fieldset>
    <button type="button" disabled={!dirty || saving} onClick={() => {
      setDraft(cardContent(card)); setCorrectionReason(""); onDirty(false); setError(""); setNotice("");
    }}>Discard edits</button>
    <p role="status">{notice || (dirty ? "Unsaved changes" : "")}</p>
    {error && <p className="card-error" role="alert">{error}</p>}
  </form>;
}

function displayCard(card, gameId) {
  return { ...card, parent: card.parentId || gameId };
}

function Game({ game, onExit }) {
  const players = game.players
  const [cards, setCards] = useState(() => [{
    id: game.id, type: 'History', title: game.title,
    summary: game.bigPicture, tone: 'light', parent: null,
  }])
  const [selectedId, setSelectedId] = useState(game.id)
  const [loadingCards, setLoadingCards] = useState(true)
  const [loadAttempt, setLoadAttempt] = useState(0)
  const [loadError, setLoadError] = useState("")
  const [cardError, setCardError] = useState("")
  const [pending, setPending] = useState(false)
  const [dirty, setDirty] = useState(false)
  const creatingCard = useRef(false)
  const [flow, setFlow] = useState(null)
  const [flowBusy, setFlowBusy] = useState(true)
  const [flowDirty, setFlowDirty] = useState(false)
  const [sceneDirty, setSceneDirty] = useState(false)
  const [placement, setPlacement] = useState("")
  useEffect(() => { setPlacement("") }, [selectedId])

  useEffect(() => {
    let active = true
    setLoadingCards(true)
    setLoadError("")
    listCards(game.id).then(saved => {
      if (active) setCards(current => [current[0], ...saved.map(card => displayCard(card, game.id))])
    }).catch(error => {
      if (active) setLoadError(error.message)
    }).finally(() => { if (active) setLoadingCards(false) })
    return () => { active = false }
  }, [game.id, loadAttempt])

  useEffect(() => {
    const action=flow?.recentActions.at(-1)
    if(!['advance','first_pass','undo'].includes(action?.kind) && !(action?.kind === 'scene' && ['complete','correct'].includes(action.payload.scene?.kind))) return
    setLoadAttempt(attempt=>attempt+1)
  },[flow?.revision])

  function selectCard(id) {
    if (pending) return
    if ((dirty || sceneDirty) && id !== selectedId) {
      setCardError("Save or discard your card edits before selecting another card.")
      return
    }
    setCardError("")
    setSelectedId(id)
  }

  function leaveGame() {
    if (pending || flowBusy) return
    if (dirty || flowDirty || sceneDirty) { setCardError("Save or discard your card, Scene, and flow edits before returning to setup."); return }
    onExit()
  }

  useEffect(() => {
    if (!dirty && !flowDirty && !sceneDirty) return
    const warn = event => { event.preventDefault(); event.returnValue = "" }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty, flowDirty, sceneDirty])
  const [railOpen, setRailOpen] = useState(true)
  const selected = cards.find(c => c.id === selectedId) || cards[0]
  const parent = cards.find(c => c.id === selected.parent)
  const children = cards.filter(c => c.parent === selected.id).sort((a,b) => a.position - b.position)
  const periods = cards.filter(c => c.type === 'Period').sort((a,b) => a.position - b.position)
  const bounded = selected.type === 'History' && Boolean(flow?.state.startingPeriodId)
  const beforeId = placement || (bounded ? flow.state.endingPeriodId : null)
  const canAdd = !(flow?.state.step === 'setup' && selected.type === 'Event') && flow?.state.sessionStatus !== 'paused' && !flow?.state.activeSceneId && !sceneDirty
  const activePlayer = players.find(p => p.seat === flow?.state.activeSeat)
  const breadcrumb = useMemo(() => {
    const out=[]; let current=selected
    while(current){ out.unshift(current); current=cards.find(c=>c.id===current.parent) }
    return out
  }, [selected, cards])

  const addChild = async () => {
    if (creatingCard.current || pending || flowBusy || loadingCards || loadError || selected.type === 'Scene' || !canAdd) return
    if (dirty) { setCardError("Save or discard your card edits before adding a child."); return }
    const nextType = selected.type === 'History' ? 'Period' : selected.type === 'Period' ? 'Event' : 'Scene'
    creatingCard.current = true
    setPending(true)
    setCardError("")
    try {
      const saved = await createCard(game.id, {
        type: nextType, parentId: selected.type === 'History' ? null : selected.id,
        beforeId,
        title: `Untitled ${nextType}`, summary: '', body: '', notes: '', tone: 'light',
      })
      const item = displayCard(saved, game.id)
      const refreshed = await listCards(game.id)
      setCards(current => [current[0], ...refreshed.map(card => displayCard(card, game.id))])
      setSelectedId(item.id)
    } catch (error) {
      setCardError(error.message)
    } finally {
      creatingCard.current = false
      setPending(false)
    }
  }

  return <main className="game-shell">
    <header className="topbar">
      <button className="logo-button" aria-label="Back to setup" disabled={pending || flowBusy} onClick={leaveGame}><span className="brand-mark">M</span></button>
      <div className="history-title"><small>HISTORY</small><strong>{cards[0].title}</strong></div>
      <div className="focus-pill"><small>CURRENT FOCUS</small><span>{flow?.state.focus || "Not yet chosen"}</span></div>
      <div className="avatars">{players.map((p,i)=><span className={p.id===activePlayer?.id?'current':''} title={`${p.name} · ${p.controller}`} key={p.id}>{p.name.slice(0,1)}</span>)}</div>
      <button className="quiet">•••</button>
    </header>

    <aside className={`turn-rail ${railOpen?'':'closed'}`}>
      <button className="rail-toggle" onClick={()=>setRailOpen(!railOpen)}>{railOpen?'‹':'›'}</button>
      <GameFlow game={game} cards={cards.filter(card => card.type !== 'History')} externalFlow={flow} onSelectCard={selectCard}
        blocked={pending || dirty || sceneDirty || loadingCards || Boolean(loadError)} onState={setFlow} onBusy={setFlowBusy} onDirty={setFlowDirty} />
    </aside>

    <section className="workspace">
      <ReferenceLibrary />
      {loadingCards && <p role="status">Loading history cards…</p>}
      {loadError && <div className="card-error" role="alert"><p>{loadError}</p><button onClick={() => setLoadAttempt(loadAttempt + 1)}>Retry loading cards</button></div>}
      {cardError && <p className="card-error" role="alert">{cardError}</p>}
      {pending && <p role="status">Saving history…</p>}
      <nav className="breadcrumbs">{breadcrumb.map((c,i)=><span key={c.id}>{i>0 && ' / '}<button onClick={()=>selectCard(c.id)}>{c.title}</button></span>)}</nav>
      {!loadingCards && !loadError && periods.length === 0 && <section className="empty-history">
        <h1>{game.title}</h1><p>{game.bigPicture}</p>
        <p>Your history is ready. Add a Period to begin building the timeline.</p>
        <button disabled={pending || flowBusy || loadingCards || Boolean(loadError)} onClick={addChild}>+ Add Period</button>
      </section>}
      <div className="timeline">
        {periods.map(period => <section className={`period-column ${period.tone}`} key={period.id}>
          <button className="period-head" onClick={()=>selectCard(period.id)}><small>{period.type}</small><strong>{period.title}</strong></button>
          <div className="event-stack">{cards.filter(c=>c.parent===period.id).map(event=><CardTile card={event} selected={selectedId===event.id} onClick={()=>selectCard(event.id)} key={event.id}/>)}</div>
        </section>)}
      </div>
    </section>

    <aside className="inspector">
      <div className="inspector-top"><span className={`tone-dot ${selected.tone}`}></span><span>{selected.type}</span><button>×</button></div>
      {selected.type === 'History' ? <><h2>{selected.title}</h2><p className="summary">{selected.summary}</p></> :
        <CardEditor key={`${selected.id}:${selected.revision}`} card={selected} gameId={game.id}
          completedScene={flow?.state.scenes?.[selected.id]?.phase === 'complete'}
          onDirty={value => { setDirty(value); setCardError("") }} onBusy={setPending} blocked={flowBusy || sceneDirty || flow?.state.sessionStatus === 'paused' || Boolean(flow?.state.activeSceneId)}
          onSaved={saved => setCards(current => current.map(card => card.id === saved.id ? displayCard(saved, game.id) : card))} />}
      {selected.type === 'Scene' && <ScenePanel key={selected.id} card={selected} cards={cards} game={game} flow={flow}
        blocked={pending || dirty || flowBusy || loadingCards || Boolean(loadError)} onState={setFlow} onBusy={setPending} onDirty={setSceneDirty} />}
      {selected.type !== 'History' && <CardHistory game={game} card={selected} revision={flow?.revision} />}
      {parent && <section className="relation"><small>PARENT</small><button onClick={()=>selectCard(parent.id)}><span>{parent.type}</span><strong>{parent.title}</strong><b>↑</b></button></section>}
      <section className="relation"><div className="relation-label"><small>CHILDREN · CHRONOLOGICAL ORDER</small><span>{children.length}</span></div>{children.map(c=><button onClick={()=>selectCard(c.id)} key={c.id}><span>{c.type}{c.id === flow?.state.startingPeriodId ? ' · Starting bookend' : c.id === flow?.state.endingPeriodId ? ' · Ending bookend' : ''}</span><strong>{c.title}</strong><b>→</b></button>)}{selected.type!=='Scene'&&<><label>New card placement<select value={beforeId || ''} disabled={pending || flowBusy} onChange={e => setPlacement(e.target.value)}>{!bounded && <option value="">After all existing cards</option>}{children.filter(c => !bounded || c.id !== flow.state.startingPeriodId).map(c => <option key={c.id} value={c.id}>Before {c.title}</option>)}</select></label><button className="add-child" disabled={pending || flowBusy || loadingCards || Boolean(loadError) || !canAdd} onClick={addChild}>+ Add {selected.type==='History'?'Period':selected.type==='Period'?'Event':'Scene'}</button>{!canAdd && <p>{flow?.state.sessionStatus === "paused" ? "Resume the session to create cards." : flow?.state.activeSceneId ? "Complete the active Scene before creating another card." : "Scenes become available after setup."}</p>}</>}</section>
    </aside>
  </main>
}

export default function App() {
  const [players, setPlayers] = useState(initialPlayers);
  const [title, setTitle] = useState("");
  const [bigPicture, setBigPicture] = useState("");
  const [game, setGame] = useState(null);
  const [gameId, setGameId] = useState(() => new URLSearchParams(window.location.search).get("game"));
  const [isResuming, setIsResuming] = useState(() => Boolean(new URLSearchParams(window.location.search).get("game")));

  useEffect(() => {
    if (!gameId || game?.id === gameId) {
      setIsResuming(false);
      return;
    }
    let active = true;
    setIsResuming(true);
    setError("");
    getGame(gameId).then(saved => {
      if (active) setGame(saved);
    }).catch(error => {
      if (active) {
        setError(`Could not resume this history: ${error.message}`);
        setGameId(null);
        updateGameUrl(null);
      }
    }).finally(() => {
      if (active) setIsResuming(false);
    });
    return () => { active = false; };
  }, [gameId]);

  function resumeGame(id) {
    setIsResuming(true);
    updateGameUrl(id);
    setGameId(id);
  }

  function exitGame() {
    setGame(null);
    setGameId(null);
    setIsResuming(false);
    updateGameUrl(null);
  }
  const [isCreating, setIsCreating] = useState(false);
  const [error, setError] = useState("");
  const creating = useRef(false);

  async function startGame(event) {
    event.preventDefault();
    if (creating.current) return;
    setError("");
    const input = {
      title: title.trim(), bigPicture: bigPicture.trim(),
      players: players.map(player => ({
        name: player.name.trim(), controller: player.kind.toLowerCase(),
        personaPrompt: player.kind === "AI" ? player.prompt.trim() : null,
      })),
    };
    if (!input.title || !input.bigPicture || input.players.some(player =>
      !player.name || (player.controller === "ai" && !player.personaPrompt)
    )) {
      setError("Enter a title, a big picture, a name for every player, and a persona for each AI seat.");
      return;
    }
    creating.current = true;
    setIsCreating(true);
    try {
      const saved = await createGame(input);
      setGame(saved);
      updateGameUrl(saved.id);
      setGameId(saved.id);
    } catch (error) {
      setError(error.message || "The game could not be created. Please try again.");
    } finally {
      creating.current = false;
      setIsCreating(false);
    }
  }

  if (isResuming) return <main className="resume-loading">
    <p role="status">Opening saved history…</p>
    <button onClick={exitGame}>Back to setup</button>
  </main>;

  return game ? (
    <Game key={game.id} game={game} onExit={exitGame} />
  ) : (
    <Setup players={players} setPlayers={setPlayers}
      title={title} setTitle={setTitle} bigPicture={bigPicture} setBigPicture={setBigPicture}
      onStart={startGame} isCreating={isCreating} error={error} onResume={resumeGame} />
  );
}
