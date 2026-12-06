import assert from 'node:assert/strict';
import test from 'node:test';
import {makeSublineRotation,SUBLINE_INTERVAL_MS,SUBLINES} from './src/sublines.mjs';

function fakeClock(onChange){
 let time=0,id=0;const jobs=new Map();
 const rotation=makeSublineRotation(onChange,{
  now:()=>time,
  schedule:(fn,ms)=>{jobs.set(++id,{fn,due:time+ms});return id;},
  cancel:handle=>jobs.delete(handle),
 });
 function advance(ms){
  const until=time+ms;
  while(jobs.size){
   const [handle,next]=[...jobs].sort((a,b)=>a[1].due-b[1].due)[0];
   if(next.due>until)break;
   time=next.due;jobs.delete(handle);next.fn();
  }
  time=until;
 }
 return {...rotation,advance};
}
test('rotates at ten minutes, covers all 18 lines, then wraps',()=>{
 assert.equal(SUBLINE_INTERVAL_MS,600000);
 assert.equal(SUBLINES.length,18);
 assert.equal(new Set(SUBLINES).size,18);
 const seen=[];const clock=fakeClock(i=>seen.push(i));
 clock.resume();clock.resume();clock.advance(599999);assert.deepEqual(seen,[]);
 clock.advance(1);assert.deepEqual(seen,[1]);
 clock.advance(600000*17);
 assert.deepEqual(seen,[...Array.from({length:17},(_,i)=>i+1),0]);
});
test('reviewing or speaking pauses elapsed time and does not skip a line',()=>{
 const seen=[];const clock=fakeClock(i=>seen.push(i));
 clock.resume();clock.advance(240000);clock.pause();clock.pause();
 clock.advance(1200000);assert.deepEqual(seen,[]);
 clock.resume();clock.advance(359999);assert.deepEqual(seen,[]);
 clock.advance(1);assert.deepEqual(seen,[1]);
});
