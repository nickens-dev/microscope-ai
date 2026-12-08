import { useEffect,useRef,useState } from 'react';
import { listOracles,rollOracle } from './api/games.js';

export default function SetupOracle({onBigPicture,onPalette,hasBigPicture=false,hasPaletteDraft=false,disabled=false}) {
  const [oracles,setOracles]=useState([]);
  const [id,setId]=useState('');
  const [result,setResult]=useState(null);
  const [dice,setDice]=useState('');
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const guard=useRef(false);
  useEffect(()=>{let active=true;listOracles().then(items=>{if(active){setOracles(items);setId(items[0]?.id || '')}}).catch(error=>{if(active)setError(error.message)});return()=>{active=false}},[]);
  async function generate(input) {
    if(disabled || guard.current || !id)return;
    let request=input;
    if(!request){
      if(dice.trim()){
        const values=dice.trim().split(/[\s,]+/).map(Number);
        if(values.length!==6 || values.some(value=>!Number.isInteger(value)||value<1||value>6)){setError('Enter six d6 values from 1 to 6, or leave blank for a random roll.');return}
        request={dice:values};
      } else request={};
    }
    guard.current=true;setBusy(true);setError('');
    try{setResult(await rollOracle(id,request))}catch(error){setError(error.message)}finally{guard.current=false;setBusy(false)}
  }
  return <details className="setup-oracle"><summary>Quick setup · roll an Explorer Oracle</summary>
    <p>A starting idea for the table to interpret. Generating or swapping a prompt changes no saved game state.</p>
    {error && <p role="alert">{error}</p>}
    <label>Oracle<select value={id} disabled={busy||disabled} onChange={e=>{setId(e.target.value);setResult(null)}}>{oracles.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
    <label>Optional six d6 · trend, A column/row, impact, B column/row<input value={dice} disabled={busy||disabled} placeholder="Leave blank to roll, or e.g. 6 6 5 1 3 4" onChange={e=>setDice(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();generate()}}} /></label>
    <button type="button" disabled={busy||disabled||!id} onClick={()=>generate()}>{busy ? 'Rolling…' : 'Roll setup idea'}</button>
    {result && <div className="oracle-result">
      <p className="oracle-premise">{result.bigPicture}</p><p>Dice: {result.dice.join(' · ')}{result.swapped ? ' · elements swapped' : ''}</p>
      <button type="button" disabled={busy||disabled} onClick={()=>generate({dice:result.dice,swap:!result.swapped})}>Swap the two elements</button>
      {onBigPicture && <button type="button" disabled={disabled} onClick={()=>onBigPicture(result.bigPicture)}>{hasBigPicture ? 'Replace Big Picture with this idea' : 'Use as Big Picture'}</button>}
      <h4>Palette discussion examples</h4><p>Suggested Yes: {result.paletteYes}</p><p>Suggested No: {result.paletteNo}</p>
      {onPalette && <><button type="button" disabled={disabled} onClick={()=>onPalette('yes',result.paletteYes)}>{hasPaletteDraft ? 'Replace Palette draft with suggested Yes' : 'Draft suggested Yes for this player'}</button><button type="button" disabled={disabled} onClick={()=>onPalette('no',result.paletteNo)}>{hasPaletteDraft ? 'Replace Palette draft with suggested No' : 'Draft suggested No for this player'}</button></>}
      <p>{result.notice}</p><small>Oracle: {result.sourceTitle}, pp. {result.sourcePages.join(', ')}.</small><p>{result.paletteProvenance}</p>
    </div>}
  </details>;
}
