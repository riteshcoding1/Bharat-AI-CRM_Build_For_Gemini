// Time periods follow the original Scaler greeting, localized for the Indian shop counter.
const periodClock=new Intl.DateTimeFormat('en-IN',{timeZone:'Asia/Kolkata',hour:'numeric',hourCycle:'h23',day:'numeric',month:'numeric'});
const dayLabel=new Intl.DateTimeFormat('hi-IN',{timeZone:'Asia/Kolkata',weekday:'long',day:'numeric',month:'long'});
const greetings={
 morning:{title:'सुप्रभात!',subtitles:['आज की पहली उधारी बोलकर लिखें।','बताइए, आज किसका खाता देखें?']},
 afternoon:{title:'नमस्कार!',subtitles:['किसके खाते में उधारी लिखनी है?','ग्राहक का नाम और सामान बोलिए।']},
 evening:{title:'शुभ संध्या!',subtitles:['किस ग्राहक का बाकी देखना है?','शाम का हिसाब बोलकर पूरा करें।']},
 night:{title:'नमस्ते!',subtitles:['दुकान का बाकी हिसाब देख लें।','ग्राहक का नाम बोलिए, खाता देख लेते हैं।']},
};
export function getShopGreeting(now=new Date(),shopkeeperName=''){
 const parts=Object.fromEntries(periodClock.formatToParts(now).map(part=>[part.type,part.value]));
 const hour=Number(parts.hour);
 const period=hour>=5&&hour<12?'morning':hour>=12&&hour<17?'afternoon':hour>=17&&hour<22?'evening':'night';
 const {title,subtitles}=greetings[period];
 const name=shopkeeperName.trim();
 return {period,title:name?name+', '+title:title,subtitle:subtitles[(Number(parts.day)+Number(parts.month))%subtitles.length],dateLabel:dayLabel.format(now)};
}
