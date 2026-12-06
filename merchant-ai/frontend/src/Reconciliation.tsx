import {useEffect,useRef,useState,type FormEvent} from 'react';
import {rupees} from './voice';

type Customer={id:number;name:string};
type LedgerEntry={kind:'sale'|'payment';id:string;date:string;detail:string;reference:string;delta_paise:number;balance_paise:number;matched:boolean};
type Statement={customer:string;customer_id:number;opening_paise:number;sales_paise:number;payments_paise:number;balance_paise:number;matched:boolean;entries:LedgerEntry[]};
type Pending={fingerprint:string;key:string};

async function request<T>(path:string,options?:RequestInit):Promise<T>{
 const response=await fetch(path,options);
 const body=await response.json();
 if(!response.ok)throw new Error(typeof body.detail==='string'?body.detail:'Check the fields and try again.');
 return body as T;
}

function paise(raw:string):number|null{
 const parts=/^(\d{1,8})(?:\.(\d{1,2}))?$/.exec(raw.trim());
 if(!parts)return null;
 return Number(parts[1])*100+Number((parts[2]??'').padEnd(2,'0'));
}

export default function Reconciliation(){
 const [people,setPeople]=useState<Customer[]>([]);
 const [selected,setSelected]=useState('');
 const [statement,setStatement]=useState<Statement|null>(null);
 const [notice,setNotice]=useState('');
 const [external,setExternal]=useState('');
 const [method,setMethod]=useState('cash');
 const [version,refresh]=useState(0);
 const [busy,setBusy]=useState(false);
 const [loading,setLoading]=useState(false);
 const pending=useRef<Pending|null>(null);
 const inFlight=useRef(false);

 useEffect(()=>{
  const controller=new AbortController();
  void request<{customers:Customer[]}>('/customers',{signal:controller.signal})
   .then(r=>setPeople(r.customers))
   .catch(error=>{if(!controller.signal.aborted)setNotice(error.message);});
  return ()=>controller.abort();
 },[]);
 useEffect(()=>{
  setStatement(null);
  if(!selected)return;
  const controller=new AbortController();
  setLoading(true);
  void request<Statement>('/reconciliation/'+selected,{signal:controller.signal})
   .then(setStatement)
   .catch(error=>{if(!controller.signal.aborted)setNotice(error.message);})
   .finally(()=>{if(!controller.signal.aborted)setLoading(false);});
  return ()=>controller.abort();
 },[selected,version]);

 async function submit(event:FormEvent<HTMLFormElement>){
  event.preventDefault();
  if(!statement||statement.customer_id!==Number(selected)||inFlight.current)return;
  const form=event.currentTarget;
  const fields=new FormData(form);
  const amount=paise(String(fields.get('amount')??''));
  if(!amount||amount>statement.balance_paise){setNotice('Enter a positive amount no higher than the outstanding balance.');return;}
  const reference=String(fields.get('reference')??'').trim();
  const fingerprint=JSON.stringify([selected,amount,method,reference]);
  const key=pending.current?.fingerprint===fingerprint?pending.current.key:crypto.randomUUID();
  pending.current={fingerprint,key};
  inFlight.current=true;setBusy(true);setNotice('');
  try{
   const result=await request<{status:string}>('/reconciliation/'+selected+'/payments',{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
     payment_id:key,amount_paise:amount,expected_balance_paise:statement.balance_paise,method,reference
    })
   });
   pending.current=null;
   form.reset();setMethod('cash');
   setNotice(result.status==='already_recorded'?'Payment was already recorded. No duplicate was added.':'Received payment recorded. No money was moved.');
   setStatement(null);refresh(n=>n+1);
  }catch(error){setNotice(error instanceof Error?error.message:'Could not verify the payment. Retry with the same details.');}
  finally{inFlight.current=false;setBusy(false);}
 }

 const externalPaise=paise(external);
 const difference=statement&&externalPaise!==null?statement.balance_paise-externalPaise:null;

 return <section className="records"><section className="pane" aria-label="Ledger reconciliation">
  <div className="records-head"><h2>Customer ledger</h2></div>
  <div className="entry-form">
   <label>Customer<select value={selected} disabled={busy} onChange={event=>{
    setSelected(event.target.value);setExternal('');setNotice('');setMethod('cash');
    setLoading(Boolean(event.target.value));setStatement(null);
   }}><option value="">Choose a customer</option>{people.map(c=><option key={c.id} value={c.id}>{c.name}{people.some(other=>other.name===c.name&&other.id!==c.id)?' · #'+c.id:''}</option>)}</select></label>
   <button type="button" className="secondary" disabled={!selected||busy||loading} onClick={()=>{setNotice('');refresh(n=>n+1);}}>Refresh ledger</button>
  </div>
  {loading&&<p className="empty-records">Reading posted ledger entries…</p>}
  {!selected&&!loading&&<p className="empty-records">Select a customer to verify their balance and see sales and payments.</p>}
  {statement&&<>
   <div className="record-list"><table><thead><tr><th>Opening</th><th>Credit sales</th><th>Payments received</th><th>Outstanding</th></tr></thead>
    <tbody><tr><td>{rupees(statement.opening_paise)}</td><td>{rupees(statement.sales_paise)}</td><td>{rupees(statement.payments_paise)}</td><td><strong>{rupees(statement.balance_paise)}</strong></td></tr></tbody></table></div>
   <p className="form-status">{statement.matched?'Posted entries match the stored ledger checkpoints.':'Ledger mismatch. Review the flagged entries before recording a payment.'}</p>
   <div className="entry-form"><label>Compare with another ledger (₹)<input type="text" inputMode="decimal" value={external} onChange={e=>setExternal(e.target.value)} placeholder="Optional closing balance"/></label>
    {difference!==null&&<p role="status">{difference===0?'Closing balances match.':'Difference: '+rupees(Math.abs(difference))+' ('+(difference>0?'this ledger is higher':'this ledger is lower')+').'}</p>}
   </div>
   <div className="record-list"><table><thead><tr><th>Date and entry</th><th>Change</th><th>Balance</th></tr></thead>
    <tbody>{statement.entries.map(row=><tr key={row.kind+row.id}><td>{new Date(row.date).toLocaleString('en-IN')}<small>{row.kind==='sale'?'Credit sale: ':'Payment: '}{row.detail}{row.reference?' · '+row.reference:''}{!row.matched?' · CHECK':''}</small></td>
    <td>{row.delta_paise>0?'+ ':'− '}{rupees(Math.abs(row.delta_paise))}</td><td>{rupees(row.balance_paise)}</td></tr>)}</tbody></table>
    {!statement.entries.length&&<p className="empty-records">No posted sales or payments after the opening balance.</p>}
   </div>
   <details className="entry-panel"><summary>Record a received payment</summary>
    <form className="entry-form" onSubmit={event=>void submit(event)}>
     <p>Only record money already received. This does not collect or transfer money.</p>
     <label>Amount (₹)<input name="amount" type="number" min="0.01" step="0.01" max={statement.balance_paise/100} required disabled={busy}/></label>
     <label>Method<select name="method" value={method} disabled={busy} onChange={event=>setMethod(event.target.value)}><option value="cash">Cash</option><option value="upi">UPI</option><option value="other">Other</option></select></label>
     <label>{method==='upi'?'UPI transaction reference':'Reference (optional)'}<input name="reference" required={method==='upi'} maxLength={80} disabled={busy}/></label>
     <button className="primary" disabled={!statement.matched||statement.balance_paise<=0||busy}>{busy?'Recording…':'Record received payment'}</button>
    </form>
   </details>
  </>}
  <p role="status" className="form-status">{notice}</p>
 </section></section>;
}
