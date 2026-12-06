import assert from 'node:assert/strict';
import test from 'node:test';
import {getShopGreeting} from './src/greeting.mjs';

test('greetings switch in Hindi at each IST time boundary',()=>{
 const at=utc=>getShopGreeting(new Date('2026-12-05T'+utc+'Z'));
 for(const [utc,period,title] of [
  ['06:29:59','morning','सुप्रभात!'],['06:30:00','afternoon','नमस्कार!'],
  ['11:29:59','afternoon','नमस्कार!'],['11:30:00','evening','शुभ संध्या!'],
  ['16:29:59','evening','शुभ संध्या!'],['16:30:00','night','नमस्ते!'],
  ['23:29:59','night','नमस्ते!'],['23:30:00','morning','सुप्रभात!'],
 ]){
  const result=at(utc);
  assert.equal(result.period,period);assert.equal(result.title,title);
  assert.match(result.subtitle,/\p{Script=Devanagari}/u);
 }
});
test('the Hindi date rolls at midnight in India, and copy varies by day',()=>{
 const at=iso=>getShopGreeting(new Date(iso));
 const before=at('2026-12-05T18:29:59Z'),after=at('2026-12-05T18:30:00Z');
 assert.match(before.dateLabel,/शनिवार/u);assert.match(after.dateLabel,/रविवार/u);
 assert.notEqual(before.subtitle,after.subtitle);
});

test('the name goes before the original simple Hindi greeting',()=>{
 const morning=new Date('2026-12-06T03:00:00Z');
 const afternoon=new Date('2026-12-06T08:30:00Z');
 assert.equal(getShopGreeting(morning,' रितेश ').title,'रितेश, सुप्रभात!');
 assert.equal(getShopGreeting(afternoon,'रितेश').title,'रितेश, नमस्कार!');
 assert.equal(getShopGreeting(afternoon,' ').title,'नमस्कार!');
});
