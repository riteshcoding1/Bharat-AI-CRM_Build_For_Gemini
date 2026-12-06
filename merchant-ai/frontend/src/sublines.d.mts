export const SUBLINES:readonly string[];
export const SUBLINE_INTERVAL_MS: number;
export function makeSublineRotation(onChange:(index:number)=>void,clock:{
 now:()=>number;
 schedule:(callback:()=>void,ms:number)=>number;
 cancel:(id:number)=>void;
}):{resume:()=>void;pause:()=>void};
