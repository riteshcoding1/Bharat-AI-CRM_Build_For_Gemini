export const NO_SPEECH_MS: number;
export const REPLY_TIMEOUT_MS: number;
export function createTurnAudio(sendStart:()=>void,sendFrame:(frame:ArrayBuffer)=>void,sendStop:()=>void): {
 frame(frame:ArrayBuffer):void;speech():boolean;finish():boolean
};
