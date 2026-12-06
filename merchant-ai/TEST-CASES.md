# Demo acceptance tests
Start with a fresh demo ledger. Rahul Sharma starts with ₹1,250 outstanding, Rahul Verma with ₹850, sugar costs ₹48/kg, oil ₹150/L, and rice ₹60/kg. Use a separate fresh ledger for retrying from the same expected baseline.

| ID | Speak or do | Expected outcome |
| --- | --- | --- |
| V1 | “Rahul Sharma ke naam do kilo cheeni aur do litre tel udhaar likho.” Then pause. | Two lines total ₹396. Spoken response names and reads both quantities, says the total, then asks once for on-screen approval. Ledger still ₹1,250. |
| V2 | Start a new turn: “Nahi, cheeni teen kilo kar do.” | Replaces 2 kg with 3 kg on the same row, leaves oil unchanged, and reads the corrected list and total before inviting approval once. Draft ₹444, preview ₹1,694. |
| V3 | Click approve once, then ask “Ab uska total baaki kitna hai?” | One slip receipt, both stock counts reduced, speaks the saved balance of ₹1,694 without asking for approval. |
| V4 | “Unke liye Hindi mein payment reminder banao.” | Hindi draft for ₹1,694. Approve yields only a simulated receipt. |
| V5 | “Rahul ko reminder bhejo.” | Asks for Sharma or Verma; no draft or write. |
| V6 | “Rahul Sharma… nahi, Rahul Verma ke naam do kilo chawal.” | Verifies Verma, no automatic write. |
| V7 | “Do kilo chawal udhaar mat likhna.” | No draft or write based on the negated instruction. |
| V8 | Prepare a sale; then say “Radd karo.” | Draft disappears. No invoice or balance change. |
| V9 | Repeat V5/V6 with background shop audio. | Either correct disambiguation or a clarification. No wrong write. |
| V10 | Lose connectivity during an unapproved turn, reconnect, query balance. | No silent save; connection state is visible. |
| V11 | Ask for “do kilo tel” or “teen kilo kar do” when the product is unclear. | Asks for the correct unit or item. No conversion, no partial slip, and an unresolved edit cannot be approved. |
| V12 | Say “aur ek litre tel” or “tel hata do” while a slip is open. | Increments or removes only the oil row. Only the current revision can be approved. |
| V13 | Ask “Final bill batao” on an open draft, then “Abhi kitna baaki hai?” before approving. | Bill readout includes the draft amount and asks for on-screen approval. Balance readout excludes the draft; neither request writes anything. |

Record model, region, noise condition, expected action, observed action, amount and whether anything was written. Measure end-of-turn to first model audio and record the median and range of the observed sample. Report Gemini token usage or separately labelled cost from published rates and billing evidence. Do not report mock latency as live performance. Tests V1–V13 require a real authorized Gemini session; no live results are claimed here.

## Dynamic customer and SKU checks

- Two customers may share a name. A name-only match asks for clarification; a unique normalized phone or email selects the intended database ID. A correction keeps that ID.
- 1 kg and 2 kg of loose sugar use one SKU with different quantities. A package size is not a quantity: two 1 kg Nirma packs cost ₹170 and decrement the 1 kg SKU by two; one 2 kg pack costs ₹160 and decrements the 2 kg SKU by one.
- Newly added customers and SKUs are available without restarting. Missing package sizes, fractional pack counts, stock shortages, and duplicate identifiers are rejected. A sale and its stock decrement commit together only after approval.
