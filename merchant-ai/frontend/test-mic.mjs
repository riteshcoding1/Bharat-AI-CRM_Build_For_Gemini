import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {runInNewContext} from 'node:vm';

function harness(){
 let Class;
 const out=[];
 runInNewContext(readFileSync(new URL('./public/mic.js',import.meta.url),'utf8'),{
  sampleRate:48000,currentTime:0,
  AudioWorkletProcessor:class{port={postMessage:data=>out.push(data)}},
  registerProcessor(_name,klass){Class=klass},
 });
 const proc=new Class();
 function frames(count,amplitude){
  for(let frame=0;frame<count;frame++){
   const chunk=new Float32Array(960);
   for(let i=0;i<chunk.length;i++)chunk[i]=amplitude*Math.sin(i*2*Math.PI/24);
   proc.process([[chunk]]);
  }
 }
 return {proc,frames,out};
}
test('silence at the start never ends the turn',()=>{
 const {proc,frames,out}=harness();
 proc.port.onmessage({data:true});frames(95,0);
 assert.equal(out.filter(x=>x==='pause').length,0);
 assert.equal(out.some(x=>x?.voicedAt!==undefined),false);
});
test('sustained speech and a pause emit PCM first, then stop once',()=>{
 const {proc,frames,out}=harness();
 proc.port.onmessage({data:true});frames(12,.15);frames(79,0);
 assert.equal(out.includes('pause'),false);
 frames(1,0);assert.equal(out.at(-1),'pause');assert.equal(out.at(-2).byteLength,640);
 frames(20,0);assert.equal(out.filter(x=>x==='pause').length,1);
});
test('speech resets a brief pause and turns do not share state',()=>{
 const {proc,frames,out}=harness();
 proc.port.onmessage({data:true});frames(12,.15);
 assert.equal(out.filter(x=>x?.voicedAt!==undefined).length,12);frames(50,0);frames(6,.15);frames(50,0);
 assert.equal(out.includes('pause'),false);
 proc.port.onmessage({data:false});const before=out.length;frames(100,.15);assert.equal(out.length,before);
 proc.port.onmessage({data:true});frames(95,0);assert.equal(out.includes('pause'),false);
});
test('Busy shop records through quiet gaps and stops only when instructed',()=>{
 const {proc,frames,out}=harness();
 proc.port.onmessage({data:{record:true,autoStop:false}});
 frames(14,.15);frames(100,0);frames(12,.14);frames(95,0);
 assert.equal(out.filter(x=>x==='pause').length,0);
 assert.equal(out.filter(x=>x?.byteLength===640).length,221);
 proc.port.onmessage({data:false});
 const before=out.length;frames(10,.15);assert.equal(out.length,before);
 proc.port.onmessage({data:{record:true,autoStop:true}});
 frames(12,.15);frames(80,0);
 assert.equal(out.filter(x=>x==='pause').length,1);
});
test('speech onset requires three consecutive voiced frames and fires once',()=>{
 const {proc,frames,out}=harness();
 proc.port.onmessage({data:{record:true,autoStop:false}});
 frames(5,0);frames(2,.15);frames(4,0);frames(2,.15);
 assert.equal(out.includes('speech-start'),false);
 frames(1,.15);assert.equal(out.at(-1),'speech-start');
 frames(20,.15);assert.equal(out.filter(x=>x==='speech-start').length,1);
});
