import {useEffect,useRef,useState} from 'react';
import {createTurnAudio,NO_SPEECH_MS,REPLY_TIMEOUT_MS} from './turn-audio.mjs';
export type SlipLine={sku:string;product:string;quantity:string;unit:'kg'|'L'|'pack';unit_price:string;amount:string};
export type Draft={draft_id:string;kind:'sale'|'cash'|'payment'|'reminder';customer:string;amount:string;message?:string;email_to?:string;email_from?:string;email_subject?:string;email_demo_route?:boolean;lines?:SlipLine[];previous_balance?:string;new_balance?:string;method_label?:string;reference?:string;cash_received?:boolean};
type Msg=Partial<Draft>&{type:string;name?:string;status?:string;text?:string;choices?:string[];balance_paise?:number;receipt?:string;receipt_lines?:SlipLine[];recorded_at?:string;balance?:string;ms?:number;remaining?:number;model?:string;data?:unknown;voice_approval_offered?:boolean;approval_source?:'voice'};
type Phase='offline'|'connecting'|'ready'|'listening'|'confirming'|'thinking';
type Event={title:string;detail:string;tone:'neutral'|'good'|'warn';id:number};
type TranscriptTurn={input:string;output:string};
export type Desk={customerBalance:{name:string;amount:string}|null;customerFormName:string|null;level:number;turns:TranscriptTurn[];phase:Phase;notice:string;model:string;input:string;output:string;draft:Draft|null;held:boolean;issue:string;receipt:Msg|null;billReceipt:Msg|null;latency:number|null;playbackLatency:number|null;turnNumber:number;usage:unknown;remaining:number;events:Event[]};
const initial:Desk={customerBalance:null,customerFormName:null,level:0,turns:[],phase:'offline',notice:'Connect when you’re ready. Your microphone starts off.',model:'',input:'',output:'',draft:null,held:false,issue:'',receipt:null,billReceipt:null,latency:null,playbackLatency:null,turnNumber:0,usage:null,remaining:8,events:[]};
export function rupees(paise:number){return new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',maximumFractionDigits:2}).format(paise/100).replace(/\.00$/,'');}
export function useVoice(voiceApprovalSupported=false){
 const [ui,setUi]=useState<Desk>(initial);
 const [voiceApproval,setVoiceApproval]=useState(()=>{try{return localStorage.getItem('merchant.voice-approval')!=='off';}catch{return true;}});
 const [busyShop,setBusyShop]=useState(()=>{try{return localStorage.getItem('merchant.busy-shop')==='1';}catch{return false;}});
 const ref=useRef<{ws?:WebSocket;ctx?:AudioContext;mic?:AudioWorkletNode;source?:MediaStreamAudioSourceNode;mute?:GainNode;stream?:MediaStream;timer?:number;silenceTimer?:number;replyTimer?:number;confirmTimer?:number;candidate?:{id:string;cash:boolean};confirming:boolean;confirmCancel:boolean;voiceApproval:boolean;supportsVoiceApproval:boolean;turnAudio?:ReturnType<typeof createTurnAudio>;recording:boolean;busyShop:boolean;pendingText?:string;textTurn?:boolean;textBusy?:boolean;sendLock:boolean;autoStart:boolean;lastMeter:number;lastVoicedAt?:number;awaitingFirstAudio?:boolean;playHead:number;voices:Set<AudioBufferSourceNode>;eventId:number} >({recording:false,busyShop,confirming:false,confirmCancel:false,voiceApproval,supportsVoiceApproval:voiceApprovalSupported,sendLock:false,autoStart:false,lastMeter:0,playHead:0,voices:new Set(),eventId:0});
 const h=ref.current;
 h.supportsVoiceApproval=voiceApprovalSupported;
 function cancelScheduledConfirmation(){window.clearTimeout(h.confirmTimer);h.candidate=undefined;}
 function changeVoiceApproval(on:boolean){
  if(h.recording||h.sendLock||ui.phase==='thinking'||ui.phase==='connecting')return;
  h.voiceApproval=on;setVoiceApproval(on);
  if(!on)cancelScheduledConfirmation();
  try{localStorage.setItem('merchant.voice-approval',on?'on':'off');}catch{}
 }
 function changeBusyShop(on:boolean){
  if(h.recording||h.sendLock||ui.phase==='thinking'||ui.phase==='connecting')return;
  h.busyShop=on;setBusyShop(on);
  try{localStorage.setItem('merchant.busy-shop',on?'1':'0');}catch{}
 }
 function patch(p:Partial<Desk>){setUi(s=>({...s,...p}));}
 function event(title:string,detail:string,tone:Event['tone']='neutral'){
  const id=++h.eventId;
  setUi(s=>({...s,events:[{title,detail,tone,id},...s.events].slice(0,8)}));
 }
 function send(x:object){if(h.ws?.readyState===WebSocket.OPEN)h.ws.send(JSON.stringify(x));}
 function stopPlayback(){for(const n of h.voices){try{n.stop();}catch{}}h.voices.clear();h.playHead=0;}
 function clearVoiceTimers(){window.clearTimeout(h.timer);window.clearTimeout(h.silenceTimer);window.clearTimeout(h.replyTimer);window.clearTimeout(h.confirmTimer);}
 function disconnect(message:string){
  const ws=h.ws;h.ws=undefined;if(ws&&ws.readyState<2)ws.close();
  clearVoiceTimers();cancelScheduledConfirmation();h.turnAudio=undefined;stopPlayback();h.recording=false;h.confirming=false;h.sendLock=false;h.autoStart=false;h.pendingText=undefined;h.textTurn=false;h.textBusy=false;
  h.stream?.getTracks().forEach(t=>t.stop());h.source?.disconnect();h.mic?.disconnect();h.mute?.disconnect();
  h.stream=h.source=h.mic=h.mute=undefined;
  if(h.ctx){void h.ctx.close().catch(()=>{});h.ctx=undefined;}
  h.lastVoicedAt=undefined;h.awaitingFirstAudio=false;
  patch({level:0,phase:'offline',notice:message,draft:null,held:false,issue:''});
 }
 useEffect(()=>()=>{const ws=h.ws;h.ws=undefined;ws?.close();h.stream?.getTracks().forEach(t=>t.stop());void h.ctx?.close().catch(()=>{});clearVoiceTimers();},[h]);
 function play(raw:ArrayBuffer){
  const c=h.ctx;if(!c||h.recording||h.textTurn||!raw.byteLength||raw.byteLength%2)return;
  const pcm=new DataView(raw);const b=c.createBuffer(1,pcm.byteLength/2,24000);const a=b.getChannelData(0);
  for(let i=0;i<a.length;i++)a[i]=pcm.getInt16(i*2,true)/32768;
  const node=c.createBufferSource();node.buffer=b;node.connect(c.destination);
  const start=Math.max(c.currentTime+.022,h.playHead);
  node.start(start);
  if(h.awaitingFirstAudio){
   h.awaitingFirstAudio=false;
   // getOutputTimestamp maps scheduled playback to the device's output clock.
   // Last voiced frame is an energy-based estimate, not a speech annotation.
   const stamp=c.getOutputTimestamp?.();
   const outputDelay=stamp&&typeof stamp.performanceTime==='number'&&typeof stamp.contextTime==='number'&&stamp.performanceTime>0
    ? Math.max(0,stamp.performanceTime+(start-stamp.contextTime)*1000-performance.now())/1000
    : start-c.currentTime+c.baseLatency+(c.outputLatency??0);
   if(h.lastVoicedAt!==undefined)patch({playbackLatency:Math.max(0,Math.round((c.currentTime-h.lastVoicedAt+outputDelay)*1000))});
  }
  h.playHead=start+b.duration;h.voices.add(node);node.onended=()=>h.voices.delete(node);
 }
 function handle(m:Msg){
  switch(m.type){
   case 'bill_receipt':patch({billReceipt:m});break;
   case 'ready': patch({customerBalance:null,turns:[],input:'',output:'',receipt:null,events:[],latency:null,playbackLatency:null,turnNumber:0,usage:null,phase:'ready',remaining:8,model:m.model??'',notice:'Ready. Press the microphone to start.'});event('Gemini Live connected',m.model??'Live voice session','good');if(h.pendingText){const text=h.pendingText;h.pendingText=undefined;dispatchText(text);}else if(h.autoStart){h.autoStart=false;void startRecording();}break;
   case 'clear':cancelScheduledConfirmation();patch({draft:null,held:false,issue:''});break;
   case 'hold':cancelScheduledConfirmation();patch({held:true});break;
   case 'open_customer_form':if(m.name)patch({customerFormName:m.name});break;
   case 'input_transcription':if(h.textTurn)break;setUi(s=>({...s,input:s.input+(m.text??'')}));break;
   case 'output_transcription':setUi(s=>({...s,output:s.output+(m.text??'')}));break;
   case 'draft':
    if((m.kind==='sale'||m.kind==='cash')&&m.voice_approval_offered&&!h.textTurn)h.candidate=m.draft_id?{id:m.draft_id,cash:m.kind==='cash'}:undefined;
    patch({draft:m as Draft,held:false,issue:'',...((m.kind==='sale'||m.kind==='payment')&&m.customer&&m.previous_balance?{customerBalance:{name:m.customer,amount:m.previous_balance}}:{}),notice:'Review the verified draft before approving.'});
    event(m.kind==='sale'?'Sale draft ready':m.kind==='cash'?'Cash bill ready':m.kind==='payment'?'Payment draft ready':'Reminder draft ready',m.customer+' · '+m.amount,'good');break;
   case 'lookup':
    if(m.status==='ambiguous'||m.status==='ambiguous_item')patch({issue:'Which one? '+(m.choices??[]).join(' / ')});
    else if(m.status!=='verified'&&m.status!=='item_verified'&&m.status!=='one_edit_per_turn')patch({issue:m.message??'Please clarify. Nothing was saved.'});
    if(m.status==='item_verified')event('Catalogue item verified','Package and price checked.','good');
    else if(m.status==='verified'&&m.customer&&m.balance_paise!=null){const amount=rupees(m.balance_paise);patch({customerBalance:{name:m.customer,amount},issue:''});event('Balance verified',m.customer+' · '+amount,'good');}
    else if(m.status==='ambiguous'||m.status==='ambiguous_item')event('More than one match',(m.choices??[]).join(' / ')+' · Nothing saved','warn');
    else event(({not_found:'Customer not found',no_balance:'No outstanding balance',cancelled:'Draft cancelled',database_required:'Database not connected'} as Record<string,string>)[m.status??'']??'Needs clarification',m.message??'Nothing saved. Refine your request.','warn');
    break;
   case 'latency':patch({latency:m.ms??null});break;
   case 'usage':patch({usage:m.data});break;
   case 'interrupted':cancelScheduledConfirmation();stopPlayback();break;
   case 'done':h.textBusy=false;window.clearTimeout(h.replyTimer);patch({phase:'ready',remaining:m.remaining??0,notice:m.remaining?'Ready for a correction or follow-up.':'Session limit reached. Reconnect to continue.'});scheduleConfirmation();break;
   case 'voice_confirmation_done':endConfirmationCapture();window.clearTimeout(h.replyTimer);
    patch({phase:'ready',level:0,notice:m.message??'No approval heard. Use the on-screen button.'});break;
   case 'receipt':
    cancelScheduledConfirmation();endConfirmationCapture();window.clearTimeout(h.replyTimer);
    patch({receipt:m,...((m.status==='cash_posted'||m.status==='posted')&&m.receipt_lines?.length?{billReceipt:m}:{}),...((m.status==='posted'||m.status==='payment_posted')&&m.customer&&m.balance?{customerBalance:{name:m.customer,amount:m.balance}}:{}),...(m.status==='busy'?{}:{phase:'ready' as const,draft:null,held:false,issue:'',
      notice:m.status==='posted'?(m.approval_source==='voice'?'Approved by voice. Slip saved.':'Slip saved. Ready for your next sale.'):m.status==='cash_posted'?'Cash sale saved. Receipt ready to print.':m.status==='payment_posted'?'Payment recorded. Balance updated.':'Ready for your next request.'})});
    event(m.status==='posted'?'Credit sale posted':m.status==='cash_posted'?'Cash sale posted':m.status==='payment_posted'?'Payment recorded':m.status==='email_accepted'?'Email accepted by provider':m.status==='simulated'?'Test reminder logged':'Nothing changed',m.message??'',m.status==='posted'||m.status==='cash_posted'||m.status==='payment_posted'||m.status==='simulated'||m.status==='email_accepted'?'good':'warn');break;
   case 'error':disconnect(m.message??'Gemini disconnected.');break;
  }
 }
 async function connect(autoStart=false, typed?:string){
  if(h.ws||ui.phase==='connecting'){disconnect('Disconnected.');return;}
  if(!typed&&(!window.AudioContext||!navigator.mediaDevices?.getUserMedia)){patch({notice:'Use HTTPS or localhost in a microphone-capable browser.'});return;}
  h.pendingText=typed;h.autoStart=autoStart;patch({level:0,phase:'connecting',notice:typed?'Connecting…':'Connecting to voice…'});
  try{
   if(!typed){const ctx=new AudioContext();h.ctx=ctx;await ctx.resume();if(h.ctx!==ctx)return;}
   const ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/voice');
   h.ws=ws;ws.binaryType='arraybuffer';
   ws.onmessage=e=>{if(h.ws!==ws)return;if(e.data instanceof ArrayBuffer)play(e.data);else handle(JSON.parse(e.data));};
   ws.onclose=()=>{if(h.ws===ws)disconnect('Session ended. Reconnect to continue.');};
   ws.onerror=()=>{if(h.ws===ws)disconnect('Could not connect to the voice service.');};
  }catch{disconnect(typed?'Could not connect.':'Could not initialize audio.');}
 }
 function dispatchText(text:string){
  if(h.ws?.readyState!==WebSocket.OPEN||h.textBusy)return;
  cancelScheduledConfirmation();stopPlayback();h.textTurn=true;h.textBusy=true;
  setUi(s=>({...s,level:0,turns:s.input||s.output?[...s.turns,{input:s.input,output:s.output}].slice(-8):s.turns,
   phase:'thinking',notice:'Checking your request…',issue:'',receipt:null,input:text,output:'',latency:null,
   playbackLatency:null,turnNumber:s.turnNumber+1,usage:null}));
  send({type:'text',text});
  const ws=h.ws;
  h.replyTimer=window.setTimeout(()=>{if(h.ws===ws)disconnect('No reply received. Send your message again to reconnect.');},REPLY_TIMEOUT_MS);
 }
 function submitText(value:string){
  const text=value.trim();
  if(!text||text.length>500||h.textBusy||h.recording||h.sendLock)return false;
  if(ui.phase==='offline'){void connect(false,text);return true;}
  if(ui.phase==='ready'&&ui.remaining>0&&h.ws?.readyState===WebSocket.OPEN){dispatchText(text);return true;}
  return false;
 }
 function endConfirmationCapture(){
  if(!h.confirming)return;
  h.confirming=false;h.recording=false;h.turnAudio=undefined;window.clearTimeout(h.timer);
  h.mic?.port.postMessage(false);h.stream?.getAudioTracks().forEach(t=>t.enabled=false);
 }
 function finishConfirmation(cancel=false){
  if(!h.confirming)return;
  h.confirmCancel=cancel;
  const sent=h.turnAudio?.finish();
  endConfirmationCapture();
  if(!sent){
   patch({phase:'ready',level:0,notice:cancel?'Use Approve & save on screen.':'No approval heard. The slip is still a draft.'});
   return;
  }
  patch({phase:'thinking',level:0,notice:cancel?'Closing voice approval…':'Checking your approval…'});
  const ws=h.ws;
  h.replyTimer=window.setTimeout(()=>{if(h.ws===ws)disconnect('Approval status not received. Check the ledger before trying again.');},REPLY_TIMEOUT_MS);
 }
 function scheduleConfirmation(){
  const candidate=h.candidate,c=h.ctx,ws=h.ws;
  if(!candidate||!c||!h.playHead||!h.voiceApproval||document.hidden||ws?.readyState!==WebSocket.OPEN)return;
  const delay=Math.max(0,h.playHead-c.currentTime+c.baseLatency+(c.outputLatency??0))*1000+180;
  h.confirmTimer=window.setTimeout(()=>{
   if(h.candidate!==candidate||h.recording||h.textBusy||h.sendLock||h.ws!==ws||!h.mic||!h.stream||document.hidden)return;
   h.candidate=undefined;h.confirming=true;h.confirmCancel=false;h.recording=true;h.lastMeter=0;
   h.turnAudio=createTurnAudio(()=>send({type:'confirm_voice_start',draft_id:candidate.id}),
    frame=>{if(h.ws===ws)ws.send(frame);},()=>send({type:'confirm_voice_stop',cancel:h.confirmCancel}));
   patch({phase:'confirming',level:0,notice:candidate.cash?'Say “कैश मिल गया” or “Cash received”. Listening for 4 seconds.':'Say “सही है” or “Approved” now. Listening for 4 seconds.' });
   h.stream.getAudioTracks().forEach(t=>t.enabled=true);h.mic.port.postMessage({record:true,autoStop:false});
   h.timer=window.setTimeout(()=>finishConfirmation(),4000);
  },delay);
 }
 useEffect(()=>{
  const onHide=()=>{if(document.hidden){cancelScheduledConfirmation();if(h.confirming)finishConfirmation(true);}};
  document.addEventListener('visibilitychange',onHide);
  return ()=>document.removeEventListener('visibilitychange',onHide);
 },[h]);
 function finish(){
  if(!h.recording)return;
  h.recording=false;clearVoiceTimers();h.mic?.port.postMessage(false);
  h.stream?.getAudioTracks().forEach(t=>t.enabled=false);
  const sent=h.turnAudio?.finish();
  h.turnAudio=undefined;
  if(!sent){
   patch({level:0,phase:'ready',notice:'No speech heard. Tap the mic to try again.'});
   return;
  }
  h.awaitingFirstAudio=true;
  patch({level:0,phase:'thinking',notice:'Checking your request…'});
  const ws=h.ws;
  h.replyTimer=window.setTimeout(()=>{if(h.ws===ws)disconnect('No reply received. Tap the mic to reconnect.');},REPLY_TIMEOUT_MS);
 }
 async function speak(){
  if(h.confirming){finishConfirmation(true);return;}
  if(h.recording){finish();return;}
  if(ui.phase!=='ready'||ui.remaining<=0)return;
  await startRecording();
 }
 async function startRecording(){
  const ws=h.ws;if(!ws||ws.readyState!==WebSocket.OPEN||h.textBusy||h.sendLock||h.recording)return;
  cancelScheduledConfirmation();h.sendLock=true;
  try{
   if(!window.AudioContext||!navigator.mediaDevices?.getUserMedia){
    patch({notice:'Use HTTPS or localhost in a microphone-capable browser.'});return;
   }
   const c=h.ctx??new AudioContext();
   if(!h.ctx){h.ctx=c;await c.resume();if(h.ws!==ws)return;}
   patch({notice:'Waiting for microphone access…'});
   if(!h.mic){
    await c.audioWorklet.addModule('/mic.js');
    if(h.ws!==ws)return;
    const stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true},video:false});
    if(h.ws!==ws){stream.getTracks().forEach(t=>t.stop());return;}
    stream.getAudioTracks().forEach(t=>t.enabled=false);h.stream=stream;h.source=c.createMediaStreamSource(stream);
    h.mic=new AudioWorkletNode(c,'merchant-mic');h.mute=c.createGain();h.mute.gain.value=0;
    h.source.connect(h.mic).connect(h.mute).connect(c.destination);
    h.mic.port.onmessage=e=>{
     if(!h.recording||h.ws?.readyState!==WebSocket.OPEN)return;
     if(e.data==='pause'){finish();return;}
     if(e.data==='speech-start'){
      if(h.turnAudio?.speech()){
       window.clearTimeout(h.silenceTimer);
       if(!h.confirming)setUi(s=>({...s,turnNumber:s.turnNumber+1}));
      }
      return;
     }
     if(typeof e.data?.voicedAt==='number'){h.lastVoicedAt=e.data.voicedAt;return;}
     if(e.data instanceof ArrayBuffer){
      // Inspect a copy-free view of the same PCM frames already sent to Gemini.
      // The waveform is a local visual meter; the WebSocket payload is unchanged.
      const now=performance.now();
      if(now-h.lastMeter>=80&&e.data.byteLength>=2&&e.data.byteLength%2===0){
       h.lastMeter=now;
       const samples=new Int16Array(e.data);let sum=0;
       for(const s of samples)sum+=(s/32768)**2;
       const level=Math.min(1,Math.sqrt(sum/samples.length)*5);
       setUi(s=>s.phase==='listening'||s.phase==='confirming'?{...s,level}:s);
      }
      h.turnAudio?.frame(e.data);
     }
    };
   }
   if(h.ws!==ws||ws.readyState!==WebSocket.OPEN)return;
   stopPlayback();h.textTurn=false;h.lastMeter=0;h.lastVoicedAt=undefined;h.awaitingFirstAudio=false;setUi(s=>({...s,level:0,turns:s.input||s.output?[...s.turns,{input:s.input,output:s.output}].slice(-8):s.turns,phase:'listening',notice:h.busyShop?'Busy shop mode is on. Tap Finish speaking when done.':'Listening. Pause when you’re done, or press again.',issue:'',receipt:null,input:'',output:'',latency:null,playbackLatency:null,usage:null}));
   h.turnAudio=createTurnAudio(()=>send({type:'start',voice_approval:h.voiceApproval&&h.supportsVoiceApproval}),frame=>{if(h.ws===ws)ws.send(frame);},()=>send({type:'stop'}));
   h.recording=true;
   h.silenceTimer=window.setTimeout(finish,NO_SPEECH_MS);
   h.stream?.getAudioTracks().forEach(t=>t.enabled=true);h.mic.port.postMessage({record:true,autoStop:!h.busyShop});
   h.timer=window.setTimeout(finish,14000);
  }catch{if(h.ws===ws)patch({level:0,notice:'Microphone unavailable. Check browser permissions.'});}
  finally{if(h.ws===ws)h.sendLock=false;}
 }
 function approve(){if(ui.phase==='ready'&&ui.draft&&!ui.held){cancelScheduledConfirmation();const email=ui.draft.kind==='reminder'&&!!ui.draft.email_to;send({type:email?'send_reminder_email':'approve',draft_id:ui.draft.draft_id});patch({phase:'thinking',notice:email?'Submitting approved email…':'Saving the approved draft…'});}}
 function discard(){if(ui.phase==='ready'&&ui.draft){cancelScheduledConfirmation();send({type:'dismiss'});patch({draft:null,held:false,issue:''});event('Draft discarded','Nothing saved.');}}
 function toggleMic(){if(h.confirming)return finishConfirmation(true);if(ui.phase==='offline')return connect(true);if(ui.phase==='listening'||(ui.phase==='ready'&&ui.remaining>0))return speak();if(ui.phase!=='thinking')return connect();}
 function reset(){disconnect('Connect when you’re ready. Your microphone starts off.');setUi({...initial});}
 function takeCustomerForm(){patch({customerFormName:null});}
 return {ui,connect,speak,approve,discard,reset,toggleMic,busyShop,changeBusyShop,submitText,voiceApproval,changeVoiceApproval,skipVoiceApproval:()=>finishConfirmation(true),takeCustomerForm};
}
