// Non-global Gemini 3.8 Live on-demand USD / million tokens, checked 2026-12-06.
// https://cloud.google.com/gemini-enterprise-agent-platform/generative-ai/pricing
const input={TEXT:.75,AUDIO:3,IMAGE:1,VIDEO:1};
const output={TEXT:4.5,AUDIO:12,VIDEO:1};
function detailCost(details, expected, rates){
 if(!Number.isInteger(expected)||expected<0)return null;
 if(expected===0&&details==null)return 0;
 if(!Array.isArray(details))return null;
 let count=0,cost=0;
 for(const d of details){
  if(!Object.hasOwn(rates,d?.modality)||!Number.isInteger(d.token_count)||d.token_count<0)return null;
  count+=d.token_count;cost+=rates[d.modality]*d.token_count;
 }
 return count===expected?cost:null;
}
export function reminderCostUsd(model,usage){
 if(model!=='gemini-3.8-live'||!usage||usage.cached_content_token_count)return null;
 const a=detailCost(usage.prompt_tokens_details,usage.prompt_token_count,input);
 const b=detailCost(usage.response_tokens_details,usage.response_token_count,output);
 const toolCount=usage.tool_use_prompt_token_count??0;
 const c=detailCost(usage.tool_use_prompt_tokens_details,toolCount,input);
 const thoughts=usage.thoughts_token_count??0;
 if(a===null||b===null||c===null||!Number.isInteger(thoughts)||thoughts<0||!usage.response_tokens_details?.some(d=>d.modality==='AUDIO'&&d.token_count>0))return null;
 if(usage.total_token_count!==undefined&&usage.total_token_count!==usage.prompt_token_count+usage.response_token_count+toolCount+thoughts)return null;
 return (a+b+c+thoughts*output.TEXT)/1e6;
}
