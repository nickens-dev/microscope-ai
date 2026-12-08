import { useEffect, useState } from "react";
import { cardVersions, listContributions } from "./api/games.js";

export default function CardHistory({game,card,revision}) {
  const [history,setHistory]=useState(null);
  const [error,setError]=useState("");
  useEffect(()=>{
    let active=true;setHistory(null);setError("");
    Promise.all([cardVersions(game.id,card.id),listContributions(game.id)]).then(([versions,contributions])=>{
      if(active)setHistory({versions,contributions:contributions.filter(c=>c.snapshots.some(snapshot=>snapshot.id===card.id))});
    }).catch(error=>{if(active)setError(error.message)});
    return()=>{active=false};
  },[game.id,card.id,card.revision,revision]);
  const name=seat=>game.players.find(p=>p.seat===seat)?.name || "Author not recorded";
  return <details className="card-history"><summary>Content versions and accepted contributions</summary>
    {error && <p role="alert">{error}</p>}
    {!history && !error && <p>Loading history…</p>}
    {history && <>
      <p>Saved content version {card.revision}. Creator: {name(card.creatorSeat)}{card.creationRound ? ` · round ${card.creationRound} · ${card.creationStep}` : ""}.</p>
      <h4>Contribution acceptance</h4>
      {!history.contributions.length && <p>No contribution acceptance is recorded for this card. Older histories may have incomplete provenance.</p>}
      {history.contributions.map(item=><details key={item.id}><summary>{name(item.seat)} · session {item.sessionNumber || "not recorded"} · round {item.roundNumber} · {item.step.replaceAll("_"," ")} · {item.withdrawnAtRevision ? "acceptance withdrawn by flow undo" : "accepted"}</summary>
        <p>{item.focus ? `Focus: ${item.focus}` : item.legacyId ? `Explored Legacy: ${item.legacySubject || "Subject not recorded"}` : "Setup First Pass"}</p>
        {item.snapshots.filter(snapshot=>snapshot.id===card.id).map(snapshot=><div key={snapshot.id}><p>Accepted content version {snapshot.version}: {snapshot.content.title}</p><p>{snapshot.content.summary}</p><p>{snapshot.content.body}</p>{snapshot.content.scene && <p>Scene Question: {snapshot.content.scene.question} · {snapshot.content.scene.moot ? `Moot: ${snapshot.content.scene.mootReason}` : `Answer: ${snapshot.content.scene.answer}`}</p>}</div>)}
      </details>)}
      <h4>Saved versions</h4>{history.versions.map(item=><details key={item.version}><summary>Version {item.version} · {name(item.actorSeat)} · {item.reason}</summary><p>{item.content.title}</p><p>{item.content.summary}</p><p>{item.content.body}</p></details>)}
    </>}
  </details>;
}
