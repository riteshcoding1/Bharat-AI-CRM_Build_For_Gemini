import {test} from 'node:test';
import assert from 'node:assert/strict';
import {reminderCostUsd} from './src/voice-cost.mjs';
const usage={prompt_token_count:400,response_token_count:100,total_token_count:525,thoughts_token_count:5,tool_use_prompt_token_count:20,
 prompt_tokens_details:[{modality:'TEXT',token_count:300},{modality:'AUDIO',token_count:100}],
 response_tokens_details:[{modality:'AUDIO',token_count:90},{modality:'TEXT',token_count:10}],
 tool_use_prompt_tokens_details:[{modality:'TEXT',token_count:20}]};
test('reported counts are priced by modality without double counting reasoning',()=>{
 assert.equal(reminderCostUsd('gemini-3.8-live',usage),(225+300+1080+45+15+22.5)/1e6);
});
test('missing modality counts, inconsistent totals, cache, or a different model are not quoted',()=>{
 for(const u of [{...usage,prompt_tokens_details:undefined},{...usage,total_token_count:520},{...usage,cached_content_token_count:10}])
  assert.equal(reminderCostUsd('gemini-3.8-live',u),null);
 assert.equal(reminderCostUsd('another',usage),null);
});
