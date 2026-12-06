export const SUBLINES = Object.freeze([
 "आज किसका खाता देखें?",
 "ग्राहक का नाम और सामान बोलिए।",
 "बोलिए, मैं लिख लेता हूँ।",
 "बस बोलिए, फिर पर्ची देख लीजिए।",
 "आज की पहली एंट्री कौन सी होगी?",
 "किसका उधार लिखना है?",
 "किसी ग्राहक का बकाया पूछिए।",
 "“राहुल शर्मा का बैलेंस बताइए” बोलकर देखिए।",
 "पर्ची में कुछ ग़लत लगे? बोलकर सुधारिए।",
 "दुकान की रौनक बनी रहे।",
 "हिसाब हम संभालेंगे, आप ग्राहक संभालिए।",
 "कॉपी-पेन छोड़िए, आवाज़ से लिखिए।",
 "हिंदी या हिंग्लिश, जैसे चाहें बोलिए।",
 "एक साथ कई सामान बोल सकते हैं।",
 "“चीनी तीन किलो कर दीजिए” बोलकर देखिए।",
 "पर्ची देख लीजिए, फिर उधारी दर्ज कीजिए।",
 "“एक किलो वाला निरमा” बोलिए, ताकि सही पैक चुना जाए।",
 "कितना बाकी है? बस ग्राहक का नाम लेकर पूछिए।"
]);
export const SUBLINE_INTERVAL_MS=10*60*1000;

/** Each phrase gets ten visible, idle minutes; pause and resume keep time left. */
export function makeSublineRotation(onChange,{now,schedule,cancel}){
 let index=0, remaining=SUBLINE_INTERVAL_MS, started=0, timer=null;
 function resume(){
  if(timer!==null)return;
  started=now();
  timer=schedule(()=>{
   timer=null;
   remaining=SUBLINE_INTERVAL_MS;
   index=(index+1)%SUBLINES.length;
   onChange(index);
   resume();
  },remaining);
 }
 function pause(){
  if(timer===null)return;
  cancel(timer);
  timer=null;
  remaining=Math.max(0,remaining-(now()-started));
 }
 return {resume,pause};
}
