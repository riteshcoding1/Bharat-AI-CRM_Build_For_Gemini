import {createRoot} from 'react-dom/client';
import {useEffect,useRef,useState} from 'react';
import {useVoice,type Desk} from './voice';
import {getShopGreeting} from './greeting.mjs';
import {SUBLINES,makeSublineRotation} from './sublines.mjs';
import {Records} from './Records';
import Reconciliation from './Reconciliation';
import {reminderCostUsd} from './voice-cost.mjs';
import './style.css';
import {BusinessHome} from './BusinessHome';

type Health={cloud_configured:boolean;database_configured:boolean;model:string;text_supported?:boolean;reviewer_mode?:boolean;voice_approval_supported?:boolean};
type Tab='voice'|'customers'|'stock'|'ledger'|'history';
const tabs=[['voice','Assistant'],['customers','Customers'],['stock','Stock'],['ledger','Ledger'],['history','History']] as const;
const examples=['Rahul Sharma ka balance kitna hai?','Rahul Sharma ke naam do kilo cheeni aur do litre tel udhaar likho.','Rahul Sharma ke liye payment reminder banao.','Do kilo cheeni ka cash bill banao.','Rahul Sharma ke ₹1,200 aa gaye.'];
function Icon({name,size=20}:{name:Tab|'wave'|'plus'|'arrow'|'stop'|'check'|'close'|'panel';size?:number}){
 return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
 {name==='voice'?<><rect x="9" y="3" width="6" height="12" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3m-3 0h6"/></>:name==='customers'?<><circle cx="10" cy="8" r="3"/><path d="M3 20v-2a4 4 0 0 1 4-4h6a4 4 0 0 1 4 4v2M17 5a3 3 0 0 1 0 6m2 3a4 4 0 0 1 2 4v2"/></>:name==='stock'?<><path d="m3 7 9-4 9 4v10l-9 4-9-4zm0 0 9 4 9-4m-9 4v10M7.5 5l9 4"/></>:name==='ledger'?<><rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 8h8m-8 4h8m-8 4h5"/></>:name==='history'?<><path d="M3 12a9 9 0 1 1 2.6 6.4M3 5v7h7M12 7v5l3 2"/></>:name==='wave'?<path d="M3 10v4M7 6v12M12 3v18M17 7v10M21 10v4"/>:name==='plus'?<path d="M12 5v14M5 12h14"/>:name==='arrow'?<path d="M5 12h14m-6-6 6 6-6 6"/>:name==='stop'?<rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor" stroke="none"/>:name==='check'?<path d="m5 12 4 4L19 6"/>:name==='panel'?<><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/></>:<path d="m6 6 12 12M18 6 6 18"/>}
 </svg>;
}
function VoiceGlyph({phase,level}:{phase:Desk['phase'];level:number}){
 if(phase==='listening'||phase==='confirming')return <span className="voice-wave" aria-hidden="true">{[.43,.75,1,.68,.42].map((weight,i)=><span key={i} style={{height:4+weight*(8+24*level)}}/>)}</span>;
 if(phase==='thinking'||phase==='connecting')return <span className="voice-wait" aria-hidden="true"><i/><i/><i/></span>;
 return <Icon name="voice" size={30}/>;
}
function Brand({onChange,disabled}:{onChange:()=>void;disabled:boolean}){return <button className="brand business-change" type="button" title="Change business type" aria-label="Change business type" disabled={disabled} onClick={onChange}><span className="brand-mark"><Icon name="wave" size={21}/></span><span className="brand-copy">Merchant AI<small>Kirana Ledger</small></span></button>}
function Transcript({ui}:{ui:Desk}){
 const scroll=useRef<HTMLDivElement>(null);
 const turns=[...ui.turns,{input:ui.input,output:ui.output}].filter(t=>t.input||t.output);
 useEffect(()=>{const el=scroll.current;if(el)el.scrollTop=el.scrollHeight;},[ui.input,ui.output,ui.turns]);
 return <div className="transcript" ref={scroll} aria-live="polite">
 {turns.map((t,i)=><div className="turn" key={i}>{t.input&&<div className="chat-line user-line"><span>You</span><p>{t.input}</p></div>}{t.output&&<div className="chat-line assistant-line"><span>Merchant AI</span><p>{t.output}</p></div>}</div>)}
 {(ui.receipt?.status==='posted'||ui.receipt?.status==='payment_posted')&&<div className="saved-slip" role="status"><span className="saved-mark"><Icon name="check"/></span><div><strong>{ui.receipt.status==='payment_posted'?'Khata payment recorded':ui.receipt.approval_source==='voice'?'Slip saved by voice':'Slip saved'}</strong><p>{ui.receipt.customer} · {ui.receipt.amount}</p><p>New balance: <b>{ui.receipt.balance}</b></p></div></div>}
 {ui.receipt&&ui.receipt.status!=='posted'&&ui.receipt.status!=='payment_posted'&&ui.receipt.status!=='busy'&&<p className="receipt" role="status">{ui.receipt.message}</p>}
 </div>;
}
function SlipPanel({ui,approve,discard,correct,skip}:{ui:Desk;approve:()=>void;discard:()=>void;correct:()=>void;skip:()=>void}){
 const d=ui.draft;if(!d)return null;
 const ready=ui.phase==='ready';
 return <section className={'pane review '+(!ready?'review-busy':'')} aria-labelledby="review-title">
 <div className="sheet-handle" aria-hidden="true"/>
 <div className="draft-head"><div><p className="eyebrow">Verify before saving</p><h2 id="review-title">{d.kind==='sale'?'Udhaari slip':d.kind==='cash'?'Cash bill':d.kind==='payment'?'Khata payment':'Payment reminder draft'}</h2><p>{d.customer}</p></div><button type="button" className="icon-btn" aria-label="Cancel draft" disabled={!ready} onClick={discard}><Icon name="close"/></button></div>
 <p className="draft-state">{ui.held?'Needs clarification — resolve before approving.':d.kind==='reminder'?'Not sent · Review the message.':'Not saved · Review the details.'}</p>
 {(d.kind==='sale'||d.kind==='cash')?<>
 <table className="slip-lines"><thead><tr><th scope="col">Item</th><th scope="col">Qty</th><th scope="col">Amount</th></tr></thead><tbody>{d.lines?.map(line=><tr key={line.sku}><th scope="row">{line.product}<small>{line.unit_price} / {line.unit}</small></th><td>{line.quantity} {line.unit}</td><td>{line.amount}</td></tr>)}</tbody><tfoot><tr><th scope="row" colSpan={2}>Total</th><td>{d.amount}</td></tr></tfoot></table>
 {d.kind==='sale'?<dl className="balance"><div><dt>Pehle baaki</dt><dd>{d.previous_balance}</dd></div><div><dt>Ab baaki</dt><dd>{d.new_balance}</dd></div></dl>:<p className="muted">{d.cash_received?'Cash reported received. Confirm to record it.':'Confirm only after receiving cash.'} No customer balance changes.</p>}
 </>:d.kind==='payment'?<dl className="balance"><div><dt>Received</dt><dd>{d.amount}</dd></div><div><dt>Method</dt><dd>{d.method_label}</dd></div>{d.reference&&<div><dt>Reference</dt><dd>{d.reference}</dd></div>}<div><dt>Pehle baaki</dt><dd>{d.previous_balance}</dd></div><div><dt>Ab baaki</dt><dd>{d.new_balance}</dd></div></dl>:<>{d.email_to&&<dl className="balance"><div><dt>{d.email_demo_route?'Approved demo inbox':'To'}</dt><dd>{d.email_to}</dd></div><div><dt>From</dt><dd>{d.email_from}</dd></div><div><dt>Subject</dt><dd>{d.email_subject}</dd></div></dl>}<p className="message-preview">{d.message}</p><p className="muted">{d.email_to?'Not sent. Review the address and message before sending.':'Demo only. No email will be sent.'}</p></>}
 {ui.phase==='confirming'&&<p role="status" className="voice-confirmation"><strong>Listening for approval</strong><br/>{d.kind==='cash'?<>If you received cash, say <b lang="hi">“कैश मिल गया”</b> or <b>“Cash received”</b>.</>:<>Say <b lang="hi">“सही है”</b> or <b>“Approved”</b>.</>}</p>}
 {ui.phase==='confirming'&&<button type="button" className="secondary" onClick={skip}>Use screen instead</button>}
 <button type="button" className="correct-button" disabled={!ready||ui.remaining===0} onClick={correct}><Icon name="voice" size={17}/> Correct by voice</button>
 <div className="review-buttons"><button className="primary" disabled={!ready||ui.held} onClick={approve}>{d.kind==='sale'?'Approve & save':d.kind==='cash'?'Cash received & save':d.kind==='payment'?'Record received payment':d.email_to?'Send email':'Approve demo reminder'}</button><button className="secondary" disabled={!ready} onClick={discard}>Cancel</button></div>
 </section>;
}
function KiranaWorkspace({onHome}:{onHome:()=>void}){
 const [health,setHealth]=useState<Health>();
 const {ui,connect,speak,approve,discard,reset,toggleMic,busyShop,changeBusyShop,submitText,voiceApproval,changeVoiceApproval,skipVoiceApproval,takeCustomerForm}=useVoice(!!health?.voice_approval_supported);
 const [tab,setTab]=useState<Tab>('voice');
 const [customerSeed,setCustomerSeed]=useState<{name:string;id:number}|null>(null);
 const [collapsed,setCollapsed]=useState(false);
 const [clock,setClock]=useState(()=>new Date());
 const [subline,setSubline]=useState(0);
 const [rotation]=useState(()=>makeSublineRotation(setSubline,{
  now:()=>performance.now(),schedule:(fn,ms)=>window.setTimeout(fn,ms),cancel:id=>window.clearTimeout(id),
 }));
 const [typed,setTyped]=useState('');
 const typeBox=useRef<HTMLTextAreaElement>(null);
 useEffect(()=>{fetch('/health').then(r=>r.ok?r.json():Promise.reject()).then(setHealth).catch(()=>{});},[]);
 const inTurn=ui.phase==='listening'||ui.phase==='confirming'||ui.phase==='thinking';
 const connected=!!ui.model&&ui.phase!=='offline'&&ui.phase!=='connecting';
 const hasConversation=!!(ui.turns.length||ui.input||ui.output||ui.receipt);
 const primaryText={offline:'Tap to speak',connecting:'Cancel connection',ready:ui.remaining?'Tap to speak':'End session',listening:'Finish speaking',confirming:'Stop voice approval',thinking:'Checking…'}[ui.phase];
 const action=toggleMic;
 const canStart=!inTurn&&ui.phase!=='connecting';
 useEffect(()=>{
  if(ui.phase==='ready'&&ui.customerFormName){
   setCustomerSeed({name:ui.customerFormName,id:Date.now()});setTab('customers');takeCustomerForm();
  }
 },[ui.phase,ui.customerFormName]);
 const rotateSublines=tab==='voice'&&canStart&&!ui.draft;
 useEffect(()=>{
  const sync=()=>{if(rotateSublines&&!document.hidden)rotation.resume();else rotation.pause();};
  sync();
  document.addEventListener('visibilitychange',sync);
  return()=>{document.removeEventListener('visibilitychange',sync);rotation.pause();};
 },[rotateSublines,rotation]);
 useEffect(()=>{const update=()=>setClock(new Date());const id=window.setInterval(update,15000);document.addEventListener('visibilitychange',update);return()=>{window.clearInterval(id);document.removeEventListener('visibilitychange',update);};},[]);
 useEffect(()=>{
  const key=(e:KeyboardEvent)=>{
   if(tab!=='voice'||e.repeat||e.altKey||e.ctrlKey||e.metaKey||e.shiftKey||e.defaultPrevented)return;
   if(e.target instanceof HTMLElement&&e.target.closest('input,textarea,select,button,a,summary,[contenteditable="true"]'))return;
   if(e.code==='Space'&&ui.phase!=='thinking'){e.preventDefault();void action();}
   if(e.key==='Escape'&&ui.draft&&ui.phase==='ready'){e.preventDefault();discard();}
   if(e.key==='Enter'&&ui.draft&&!ui.draft.email_to&&ui.phase==='ready'&&!ui.held){e.preventDefault();approve();}
  };window.addEventListener('keydown',key);return()=>window.removeEventListener('keydown',key);
 },[tab,ui.phase,ui.draft,ui.held,action,approve,discard]);
 function newChat(){if(!canStart)return;if(ui.draft&&!window.confirm('Discard the unsaved draft and start a new chat?'))return;reset();setTyped('');setTab('voice');}
 function goHome(){if(!canStart)return;if(ui.draft&&!window.confirm('Discard the unsaved draft and go back to business selection?'))return;onHome();}
 function pickExample(text:string){setTyped(text);typeBox.current?.focus();}
 function sendTyped(){if(submitText(typed))setTyped('');}
 const cannotSend=!health?.text_supported||!canStart||!typed.trim()||(ui.phase==='ready'&&!ui.remaining);
 const greeting=getShopGreeting(clock,import.meta.env.VITE_SHOPKEEPER_NAME);
 const status=ui.phase==='offline'?'Not connected':ui.phase==='connecting'?'Connecting':ui.phase==='listening'?'Listening':ui.phase==='confirming'?'Listening for approval':ui.phase==='thinking'?'Working':'Ready';
 const debug=new URLSearchParams(location.search).has('debug');
 const reminderCost=ui.phase==='ready'&&ui.turnNumber===1&&ui.draft?.kind==='reminder'?reminderCostUsd(ui.model,ui.usage):null;
 return <div className={'app-shell '+(collapsed?'sidebar-collapsed':'')}>
 <header className="top"><div className="bar">
 <div className="brand-row"><Brand onChange={goHome} disabled={!canStart}/><button className="icon-btn sidebar-toggle" type="button" aria-label={collapsed?'Expand sidebar':'Collapse sidebar'} onClick={()=>setCollapsed(v=>!v)}><Icon name="panel" size={17}/></button></div>
 <span className="workspace-caption">Workspace</span>
 <nav className="nav" aria-label="Workspace">{tabs.map(([key,label])=><button key={key} title={label} aria-label={label} aria-current={tab===key?'page':undefined} disabled={inTurn&&key!==tab} onClick={()=>setTab(key)}><Icon name={key}/><span>{label}</span></button>)}</nav>
 <div className="sidebar-foot"><div className="profile-avatar">K</div><span>Kirana shop<small>Sample workspace</small></span></div>
 </div></header>
 <header className="mobile-header"><Brand onChange={goHome} disabled={!canStart}/><div className="mobile-header-actions"><span className={'connection-dot '+(connected?'online':'')} title={status} aria-label={status}/><button type="button" className="icon-btn" aria-label="Session history" disabled={inTurn} onClick={()=>setTab('history')}><Icon name="history"/></button></div></header>
 <main className={tab==='voice'?'assistant-main':'records-main'}>
 {health?.reviewer_mode&&<p className="reviewer-notice" role="note">Reviewer demo · Fictional data only. Do not enter personal or payment information. Email is off.</p>}
 {tab==='voice'?<>
 <div className="page-heading workspace-heading"><div><p className="eyebrow">Kirana workspace</p><h1>Business assistant</h1></div><div className="header-actions"><span className="connection-label"><span className={'connection-dot '+(connected?'online':'')}/>{status}</span><button type="button" className="secondary new-chat-mobile" onClick={newChat} disabled={!canStart}><Icon name="plus" size={17}/> New chat</button></div></div>
 <div className="workspace-grid">
 <section className="pane conversation" aria-labelledby="conversation-title">
 <div className="section-heading"><div><h2 id="conversation-title">Conversation</h2><p className="muted">Manage your khata through natural conversation.</p></div><button className="secondary new-chat-desktop" onClick={newChat} disabled={!canStart}><Icon name="plus" size={15}/> New chat</button></div>
 {!hasConversation?<div className="empty-conversation"><span className="empty-icon"><Icon name="wave" size={25}/></span><h3>What can I help you with?</h3><p>Check a customer’s balance, record an udhaari sale or prepare a payment reminder by voice.</p></div>:<Transcript ui={ui}/>}
 {ui.phase==='thinking'&&<p className="working-note" role="status">Checking your request…</p>}
 <div className="suggestion-block"><p className="eyebrow">Suggested requests</p><div className="suggestion-list">{examples.map(text=><button type="button" className="suggestion" key={text} disabled={!canStart||ui.phase==='ready'&&ui.remaining===0} onClick={()=>pickExample(text)}><span>{text}</span><Icon name="arrow" size={16}/></button>)}</div></div>
 </section>
 <aside className="pane context-panel" aria-label="Voice and business context">
 <section className="voice hero" aria-labelledby="voice-title">
 <p className="home-meta" lang="hi">{greeting.dateLabel} · किराना खाता</p>
 <h2 id="voice-title" lang="hi" key={ui.phase==='listening'||ui.phase==='thinking'||ui.phase==='connecting'?ui.phase:greeting.title}>{ui.phase==='confirming'?'मंज़ूरी सुन रहे हैं…':ui.phase==='listening'?'सुन रहे हैं…':ui.phase==='thinking'?'खाता जाँच रहे हैं…':ui.phase==='connecting'?'जुड़ रहे हैं…':greeting.title}</h2>
 <p className="hero-subtitle" lang="hi">{ui.phase==='listening'?'बोलिए। पूरा हो जाए तो फिर दबाएँ।':ui.phase==='thinking'?'राशि और सामान की पुष्टि हो रही है।':ui.phase==='connecting'?'आवाज़ की सेवा से जुड़ रहे हैं।':SUBLINES[subline]}</p>
 <div className="voice-actions"><div className={'mic-halo '+ui.phase}><button className="mic-button" aria-label={primaryText} onClick={action} disabled={ui.phase==='thinking'}><VoiceGlyph phase={ui.phase} level={ui.level}/></button></div>{busyShop&&ui.phase==='listening'
  ?<button type="button" className="busy-finish secondary" onClick={action}>Finish speaking</button>
  :<p className="mic-label">{primaryText}</p>}<p className="voice-status" role="status">{ui.phase==='offline'&&ui.notice==='Connect when you’re ready. Your microphone starts off.'?(busyShop?'Hindi · Hinglish · Manual finish':'Hindi · Hinglish · Auto-stop after a pause'):ui.notice}</p></div>
 <details className="voice-settings-panel" open>
  <summary>Voice settings</summary>
  <div className="voice-settings-rows">
   <div className="voice-setting-row"><label><input type="checkbox" checked={busyShop} disabled={!canStart} onChange={e=>changeBusyShop(e.currentTarget.checked)}/> Busy shop</label><small>End with Finish instead of a pause.</small></div>
   {health?.voice_approval_supported&&<div className="voice-setting-row"><label><input type="checkbox" checked={voiceApproval} disabled={!canStart} onChange={e=>changeVoiceApproval(e.currentTarget.checked)}/> Voice approval</label><small>Listen for approval for 4 seconds after a spoken slip.</small></div>}
  </div>
 </details>
 {(ui.phase==='listening'||ui.phase==='thinking')&&<div className="mic-transcript" aria-live="polite">{ui.input?<p>{ui.input}</p>:<small>{ui.phase==='listening'?'Your words will appear here as they are transcribed.':'Waiting for your transcript…'}</small>}</div>}
 {health&&!health.cloud_configured&&<p className="config-note">Live voice is unavailable until cloud credentials are configured.</p>}
 {ui.issue&&<p className="entry-issue" role="status">{ui.issue}</p>}
 {connected&&<button className="text-button disconnect" disabled={inTurn} onClick={()=>void connect()}>Disconnect</button>}
 </section>
 <section className="ledger-context" aria-labelledby="context-title">
 <h2 id="context-title" className="eyebrow">Customer balance</h2>
 {ui.customerBalance?<dl className="customer-balance"><div><dt>{ui.customerBalance.name}</dt><dd>{ui.customerBalance.amount}</dd></div></dl>:
 ui.draft?.kind==='sale'?<dl className="customer-balance"><div><dt>{ui.draft.customer}</dt><dd>{ui.draft.previous_balance}</dd></div></dl>:
 <p>Ask for a customer’s balance to see it here.</p>}
 </section>
 {ui.draft?<SlipPanel ui={ui} approve={approve} discard={discard} correct={()=>void speak()} skip={skipVoiceApproval}/>:
 <section className="slip-idle" aria-labelledby="idle-slip-title">
 <div className="execution-heading"><h2 id="idle-slip-title">Udhaari slip</h2><span>{ui.receipt?.status==='posted'?(ui.receipt.approval_source==='voice'?'Saved by voice':'Saved'):'No draft'}</span></div>
 <p>{ui.receipt?.status==='posted'?`${ui.receipt.customer} · ${ui.receipt.amount} saved.`:'Say the customer’s name and what they’re taking on credit. Review the items here before saving.'}</p>
 </section>}
 {ui.billReceipt&&<section className="slip-idle cash-receipt-card" aria-label="Latest receipt">
  <div className="execution-heading"><h2>{ui.billReceipt.kind==='cash'?'Cash receipt':'Udhaari receipt'}</h2><span>Saved</span></div>
  <p>{ui.billReceipt.kind==='cash'?ui.billReceipt.amount+' paid in cash. No customer balance changed.':ui.billReceipt.customer+' · '+ui.billReceipt.amount+' added to khata.'}</p>
  <button type="button" className="secondary" onClick={()=>window.print()}>Print receipt</button>
 </section>}
 {debug&&(ui.events.length>0||inTurn)&&<details className="execution"><summary>Session events</summary><ul className="events">{ui.events.map(e=><li key={e.id}><b>{e.title}</b><small>{e.detail}</small></li>)}</ul></details>}
 </aside>
 </div>
 <form className="type-composer unified-composer" onSubmit={e=>{e.preventDefault();sendTyped();}}>
  <textarea ref={typeBox} aria-label="Type a request" placeholder="Type a request or use the mic…" rows={2} maxLength={500}
   value={typed} onChange={e=>setTyped(e.target.value)}
   onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();if(!cannotSend)sendTyped();}}}/>
  <button type="button" className="secondary composer-mic" onClick={action} disabled={ui.phase==='thinking'}
   aria-label={primaryText} title={primaryText}><VoiceGlyph phase={ui.phase} level={ui.level}/></button>
  <button type="submit" className="primary" disabled={cannotSend}>Send</button>
 </form>
 {debug&&<details className="fold activity-panel"><summary>Session diagnostics</summary><dl className="stats"><div><dt>Voice model</dt><dd>{health?.model??'Not available'}</dd></div><div><dt>Ledger</dt><dd>{health?.database_configured?'PostgreSQL':'Sample lookups only'}</dd></div><div><dt>Server: turn end to first audio</dt><dd>{ui.latency===null?'Not measured':ui.latency.toLocaleString()+' ms'}</dd></div><div><dt>Browser: last voiced frame to playback (estimate)</dt><dd>{ui.playbackLatency===null?'Not measured':ui.playbackLatency.toLocaleString()+' ms'}</dd></div><div><dt>First-turn reminder model cost (estimate)</dt><dd>{reminderCost===null?'Not available':'$'+reminderCost.toFixed(6)+' USD'}</dd></div></dl>{ui.usage!=null&&<pre>{JSON.stringify(ui.usage,null,2)}</pre>}</details>}
 </>:tab==='ledger'?<Reconciliation/>:tab==='history'?<><div className="page-heading"><div><p className="eyebrow">Kirana workspace</p><h1>History</h1><p>Current conversation only.</p></div><button className="secondary" onClick={()=>setTab('voice')}>Back to assistant</button></div><section className="pane history-pane">{hasConversation?<Transcript ui={ui}/>:<div className="empty-conversation"><Icon name="history" size={28}/><h3>No conversation yet</h3><p>Voice requests and responses will appear here.</p></div>}</section></>:<><div className="page-heading"><div><p className="eyebrow">Kirana workspace</p><h1>{tab==='customers'?'Customers':'Stock'}</h1><p>{tab==='customers'?'Find customers by name, phone or email.':'Manage catalogue prices and available stock.'}</p></div><span className="sample-label">Sample data</span></div><Records sampleOnly={!!health?.reviewer_mode} key={tab==='customers'?customerSeed?.id??tab:tab} kind={tab} enabled={!!health?.database_configured} initialCustomerName={tab==='customers'?customerSeed?.name:undefined} onCustomerSaved={()=>setCustomerSeed(seed=>seed?{...seed,name:''}:null)}/></>}
 </main>
 {ui.billReceipt&&<article className="receipt-print">
  <h1>Merchant AI · {ui.billReceipt.kind==='cash'?'Cash receipt':'Udhaari receipt'}</h1><p>{ui.billReceipt.receipt}</p>
  {ui.billReceipt.kind==='sale'&&<p>Customer: {ui.billReceipt.customer}</p>}
  {ui.billReceipt.recorded_at&&<p>{new Date(ui.billReceipt.recorded_at).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})} IST</p>}
  <table><thead><tr><th>Item</th><th>Quantity</th><th>Price per unit</th><th>Amount</th></tr></thead>
  <tbody>{ui.billReceipt.receipt_lines?.map(r=><tr key={r.sku}><td>{r.product}</td><td>{r.quantity} {r.unit}</td><td>{r.unit_price}</td><td>{r.amount}</td></tr>)}</tbody></table>
  <p><strong>{ui.billReceipt.kind==='cash'?'Total paid in cash:':'Total added to khata:'} {ui.billReceipt.amount}</strong></p><p>Prototype receipt</p>
 </article>}
 <nav className="bottom-nav" aria-label="Mobile navigation">{tabs.slice(0,4).map(([key,label])=><button key={key} aria-current={tab===key?'page':undefined} disabled={inTurn&&key!==tab} onClick={()=>setTab(key)}><Icon name={key}/><span>{label}</span></button>)}</nav>
 </div>;
}
function App(){
 const [kirana,setKirana]=useState(()=>location.hash==='#kirana');
 useEffect(()=>{
  const update=()=>setKirana(location.hash==='#kirana');
  window.addEventListener('hashchange',update);
  return()=>window.removeEventListener('hashchange',update);
 },[]);
 useEffect(()=>{document.title=kirana?'Merchant AI | Kirana Ledger':'Bharat AI CRM | Choose your business';window.scrollTo(0,0);},[kirana]);
 return kirana?<KiranaWorkspace onHome={()=>{location.hash='';}}/>:<BusinessHome onChooseKirana={()=>{location.hash='kirana';}}/>;
}
createRoot(document.getElementById('root')!).render(<App/>);
