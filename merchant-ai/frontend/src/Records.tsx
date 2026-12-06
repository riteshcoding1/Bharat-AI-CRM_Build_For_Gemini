import {useEffect,useState,type FormEvent} from 'react';
type Customer={id:number;name:string;email:string|null;phone:string|null};
type Item={sku:string;product:string;price:string;unit:string;stock_milli:number;brand?:string};
async function request<T>(url:string,body?:object):Promise<T>{
 const r=await fetch(url,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:undefined);
 const b=await r.json();
 if(!r.ok)throw new Error(typeof b.detail==='string'?b.detail:'Check the entered fields.');
 return b;
}
export function Records({enabled,kind,initialCustomerName,onCustomerSaved,sampleOnly=false}:{enabled:boolean;sampleOnly?:boolean;kind:"customers"|"stock";initialCustomerName?:string;onCustomerSaved?:()=>void}){
 const [customerName,setCustomerName]=useState(initialCustomerName??'');
 const [customers,setCustomers]=useState<Customer[]>([]);
 const [items,setItems]=useState<Item[]>([]);
 const [unit,setUnit]=useState('pack');
 const [notice,setNotice]=useState('');
 const [query,setQuery]=useState('');
 const [loaded,setLoaded]=useState(false);
 const q=query.trim().toLocaleLowerCase();
 const visibleCustomers=customers.filter(c=>[c.name,c.phone,c.email].some(v=>v?.toLocaleLowerCase().includes(q)));
 const visibleItems=items.filter(i=>[i.product,i.sku,i.unit,i.brand??'Generic'].some(v=>v.toLocaleLowerCase().includes(q)));
 const [busy,setBusy]=useState(false);
 const load=()=>kind==='customers'?request<{customers:Customer[]}>('/customers').then(c=>setCustomers(c.customers)):request<{products:Item[]}>('/catalogue').then(i=>setItems(i.products));
 useEffect(()=>{void load().catch(()=>setNotice('Could not read the demo records.')).finally(()=>setLoaded(true));},[]);
 async function submit(e:FormEvent<HTMLFormElement>,mode:'customer'|'item'){
  e.preventDefault();const form=e.currentTarget;const fields=new FormData(form);const val=(key:string)=>String(fields.get(key)??'').trim();
  const data=mode==='customer'?{name:val('name'),email:val('email'),phone:val('phone')}:
   {name:val('name'),sku:val('sku').toUpperCase(),...(val('brand')?{brand:val('brand')}:{}),unit,package_grams:unit==='pack'?Number(val('grams')):0,
    stock_milli:Math.round(Number(val('stock'))*1000),price_paise:Math.round(Number(val('price'))*100),
    aliases:val('aliases')?val('aliases').split(',').map(x=>x.trim()).filter(Boolean):[]};
  setNotice('');setBusy(true);
  try{
   await request(mode==='customer'?'/customers':'/catalogue',data);
   form.reset();if(mode==='customer')setCustomerName('');setUnit('pack');setNotice(mode==='customer'?'Customer added.':'SKU added.');
   await load();
   if(mode==='customer'&&initialCustomerName)onCustomerSaved?.();
  }catch(err){setNotice(err instanceof Error?err.message:'Could not save.');}
  finally{setBusy(false);}
 }
 return <section className="records">
 {kind==='customers'?<section className="pane" aria-label="Customer list">
 <div className="records-head"><h2>Customer directory <span>{customers.length}</span></h2><label className="search-field"><span className="sr-only">Search customers</span><input type="search" placeholder="Search name, phone or email" value={query} onChange={e=>setQuery(e.target.value)}/></label></div>
 <div className="record-list"><table><thead><tr><th scope="col">Name</th><th scope="col">Contact</th></tr></thead><tbody>{visibleCustomers.map(c=><tr key={c.id}><td>{c.name}</td><td>{c.phone??c.email??'—'}{c.phone&&c.email&&<small>{c.email}</small>}</td></tr>)}</tbody></table>{!visibleCustomers.length&&<p className="empty-records">{!loaded?'Loading customers…':q?'No matching customers.':'No customers to display.'}</p>}</div>
 {!sampleOnly&&<details className="entry-panel" open={initialCustomerName?true:undefined}><summary>Add customer</summary><form onSubmit={e=>void submit(e,'customer')} className="entry-form">
 <label>Name<input name="name" required minLength={2} maxLength={100} value={customerName} onChange={e=>setCustomerName(e.target.value)}/></label>
 <label>Phone<input name="phone" type="tel" maxLength={40} autoFocus={!!initialCustomerName}/></label>
 <label>Email<input name="email" type="email" maxLength={150}/></label>
 <p className="muted">Enter a phone number or email. Nothing is saved until you confirm.</p>
 <button className="primary" disabled={!enabled||busy}>Save customer</button></form></details>}</section>:
 <section className="pane" aria-label="Stock list"><div className="records-head"><h2>Stock catalogue <span>{items.length}</span></h2><label className="search-field"><span className="sr-only">Search stock</span><input type="search" placeholder="Search product, brand or SKU" value={query} onChange={e=>setQuery(e.target.value)}/></label></div>
 <div className="record-list"><table><thead><tr><th scope="col">Item</th><th scope="col" className="numeric">Price</th><th scope="col" className="numeric">In stock</th></tr></thead><tbody>{visibleItems.map(i=><tr key={i.sku}><td>{i.product}<small>{i.brand??'Generic'} · {i.sku}</small></td><td className="numeric">{i.price}</td><td className="numeric">{i.stock_milli/1000} {i.unit==='pack'?'packs':i.unit}</td></tr>)}</tbody></table>{!visibleItems.length&&<p className="empty-records">{!loaded?'Loading stock…':q?'No matching items.':'No items to display.'}</p>}</div>
 {!sampleOnly&&<details className="entry-panel"><summary>Add item</summary><form onSubmit={e=>void submit(e,'item')} className="entry-form">
 <label>Product name<input name="name" required minLength={2} maxLength={100}/></label>
 <label>Brand <input name="brand" maxLength={60} placeholder="Generic if left blank"/></label>
 <label>SKU<input name="sku" required placeholder="NIRMA-500G" pattern="[A-Za-z0-9][A-Za-z0-9\-]{1,31}"/></label>
 <label>Sold by<select name="unit" value={unit} onChange={e=>setUnit(e.target.value)}><option value="pack">Pack</option><option value="kg">Loose · kg</option><option value="L">Loose · litre</option></select></label>
 {unit==='pack'&&<label>Grams per pack<input name="grams" type="number" min="1" max="50000" required/></label>}
 <label>Price per sale unit (₹)<input name="price" type="number" min=".01" max="10000" step=".01" required/></label>
 <label>Opening stock ({unit==='pack'?'packs':unit})<input name="stock" type="number" min="0" max="10000" step={unit==='pack'?'1':'.1'} required/></label>
 <label>Spoken names (optional)<input name="aliases" placeholder="cheeni, चीनी"/></label>
 <button className="primary" disabled={!enabled||busy}>Save item</button></form></details>}</section>}
 <p role="status" className="form-status">{notice||(!enabled?'Connect PostgreSQL to add records.':'')}</p>
 </section>;
}
