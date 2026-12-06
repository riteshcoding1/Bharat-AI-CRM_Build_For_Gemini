// Hold the beginning of an unconfirmed utterance locally; silent turns never reach Gemini.
export const NO_SPEECH_MS=5000;
export const REPLY_TIMEOUT_MS=15000;
export function createTurnAudio(sendStart,sendFrame,sendStop){
 let started=false, frames=[];
 return {
  frame(frame){
   if(started)sendFrame(frame);
   else { frames.push(frame); if(frames.length>12)frames.shift(); }
  },
  speech(){
   if(started)return false;
   started=true;sendStart();
   for(const frame of frames)sendFrame(frame);
   frames=[];
   return true;
  },
  finish(){
   const sent=started;
   started=false;frames=[];
   if(sent)sendStop();
   return sent;
  },
 };
}
