import './business-home.css';

export function BusinessHome({onChooseKirana}:{onChooseKirana:()=>void}){
 return <section className="business-picker"id="businessPicker" aria-labelledby="businessPickerTitle">
    <div className="picker-top">
      <a className="picker-brand" href="/" aria-label="Bharat AI CRM home">
        <span className="picker-brand-mark" aria-hidden="true">B</span>
        <span>Bharat AI CRM</span>
      </a>
      <span className="picker-step">YOUR BUSINESS WORKSPACE</span>
    </div>
    <div className="picker-content">
      <div className="picker-intro">
        <div className="picker-overline"><span className="picker-overline-line"></span> MADE FOR THE WAY INDIA DOES BUSINESS </div>
        <h1 id="businessPickerTitle">Every business<br/>has its <em>own rhythm.</em></h1>
        <p>Pick your trade. We’ll shape your workspace around the customers, conversations and everyday work that keep it moving.</p>
        <div className="picker-intro-note"><span className="note-dot"></span> Start with Kirana, our working Gemini Live demo.</div>
      </div>
      <div className="business-grid" role="group" aria-label="Choose a business type">
        <button className="business-option is-ready" type="button" onClick={onChooseKirana}>
          <span className="business-symbol" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><path d="M5 13h22l-2-7H7l-2 7Z"/><path d="M7 13v13h18V13M12 26v-8h8v8M5 13c0 2 1.4 3 3 3s3-1 3-3c0 2 1.4 3 3 3s3-1 3-3c0 2 1.4 3 3 3s3-1 3-3c0 2 1.4 3 3 3s3-1 3-3"/></svg></span>
          <span className="business-copy"><strong>Kirana shop</strong><small>Khata, udhaari and customer payments</small></span>
          <span className="business-state">LIVE DEMO <span aria-hidden="true">↗</span></span>
        </button>
        <article className="business-option is-soon">
          <span className="business-symbol" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><path d="M8 5 24 27M24 5 8 27M6 8a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM26 8a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM6 30a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM26 30a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z"/></svg></span>
          <span className="business-copy"><strong>Salon &amp; beauty</strong><small>Services, appointments and customer bills</small></span>
          <span className="business-state">Coming soon</span>
        </article>
        <article className="business-option is-soon">
          <span className="business-symbol" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><path d="m11 5 5-2 5 2 7 5-4 6-4-2v15H12V14l-4 2-4-6 7-5Z"/><path d="m11 5 5 7 5-7"/></svg></span>
          <span className="business-copy"><strong>Clothing store</strong><small>Products, sizes, orders and payments</small></span>
          <span className="business-state">Coming soon</span>
        </article>
        <article className="business-option is-soon">
          <span className="business-symbol" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><rect x="5" y="4" width="22" height="17" rx="2"/><path d="M12 27h8M16 21v6M11 9h10v7H11z"/></svg></span>
          <span className="business-copy"><strong>Electronics shop</strong><small>Devices, accessories and service records</small></span>
          <span className="business-state">Coming soon</span>
        </article>
        <article className="business-option is-soon">
          <span className="business-symbol" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><path d="M19 6a8 8 0 0 0-10 10L4 21l7 7 5-5a8 8 0 0 0 10-10l-5 5-5-5 5-5Z"/></svg></span>
          <span className="business-copy"><strong>Repair shop</strong><small>Jobs, parts, service charges and follow-ups</small></span>
          <span className="business-state">Coming soon</span>
        </article>
        <article className="business-option is-soon">
          <span className="business-symbol" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><path d="M4 13v6M8 10v12M24 10v12M28 13v6M8 16h16"/></svg></span>
          <span className="business-copy"><strong>Gym</strong><small>Memberships, plans and renewals</small></span>
          <span className="business-state">Coming soon</span>
        </article>
        <article className="business-option is-soon">
          <span className="business-symbol" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><path d="M12 4h8v8h8v8h-8v8h-8v-8H4v-8h8z"/></svg></span>
          <span className="business-copy"><strong>Medical store</strong><small>Medicines, stock and customer orders</small></span>
          <span className="business-state">Coming soon</span>
        </article>
        <article className="business-option is-soon">
          <span className="business-symbol" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><path d="M7 4v9M11 4v9M7 9h4M9 13v15M21 4v24M21 4c5 3 5 9 0 12"/></svg></span>
          <span className="business-copy"><strong>Restaurant</strong><small>Orders, tables and customer bills</small></span>
          <span className="business-state">Coming soon</span>
        </article>
        <article className="business-option is-soon">
          <span className="business-symbol" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><path d="M4 27V7l12-4 12 4v20M4 12h24M9 27v-9h14v9M12 8h.01M20 8h.01"/></svg></span>
          <span className="business-copy"><strong>Hotel / Lodging</strong><small>Bookings, guest records and payments</small></span>
          <span className="business-state">Coming soon</span>
        </article>
        <article className="business-option is-soon">
          <span className="business-symbol" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><rect x="4" y="4" width="24" height="24" rx="4"/><path d="M16 10v12M10 16h12"/></svg></span>
          <span className="business-copy"><strong>Other business</strong><small>More business types will be supported</small></span>
          <span className="business-state">Coming soon</span>
        </article>
      </div>
      <div className="picker-foot"><span>One voice-first assistant. Workflows tailored to your business.</span><span>More business types are in development.</span></div>
    </div>
  </section>;
}
