import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createTurnAudio,NO_SPEECH_MS,REPLY_TIMEOUT_MS} from './src/turn-audio.mjs';
test('stopping before speech discards audio locally, without opening a model turn',()=>{
 const events=[];
 const a=createTurnAudio(()=>events.push('start'),x=>events.push(x),()=>events.push('stop'));
 a.frame(1);a.frame(2);assert.equal(a.finish(),false);
 assert.deepEqual(events,[]);
 assert.equal(NO_SPEECH_MS,5000);assert.equal(REPLY_TIMEOUT_MS,15000);
});
test('speech sends a bounded pre-roll once, followed by live frames and a single stop',()=>{
 const events=[];
 const a=createTurnAudio(()=>events.push('start'),x=>events.push(x),()=>events.push('stop'));
 for(let i=0;i<20;i++)a.frame(i);
 assert.deepEqual(events,[]);assert.equal(a.speech(),true);assert.equal(a.speech(),false);
 a.frame(20);assert.equal(a.finish(),true);assert.equal(a.finish(),false);
 assert.deepEqual(events,['start',...Array.from({length:13},(_,i)=>8+i),'stop']);
});
