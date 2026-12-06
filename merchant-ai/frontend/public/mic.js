class Mic extends AudioWorkletProcessor {
  constructor(){super();this.f=0;this.sum=0;this.count=0;this.buf=new Int16Array(320);this.i=0;
    this.record=false;this.autoStop=true;
    this.port.onmessage=e=>{
      this.record=e.data===true||e.data?.record===true;
      this.autoStop=e.data?.autoStop!==false;
      this.sum=this.count=this.f=this.i=0;this.voiced=this.silent=this.streak=0;this.announced=false;
    };}
  process(inputs){
    const samples=inputs[0]?.[0];
    if(!samples||!this.record)return true;
    for(const s of samples){
      this.sum+=s;this.count++;this.f+=16000;
      if(this.f>=sampleRate){
        this.f-=sampleRate;
        const v=Math.max(-1,Math.min(1,this.sum/this.count));
        this.buf[this.i++]=v<0?v*32768:v*32767;this.sum=this.count=0;
        if(this.i===320){
          let energy=0;
          for(const value of this.buf)energy+=value*value;
          const hasSpeech=energy/320>340*340;
          if(hasSpeech){this.voiced++;this.streak++;this.silent=0;this.port.postMessage({voicedAt:currentTime});}
          else {this.silent++;this.streak=0;}
          this.port.postMessage(this.buf.buffer,[this.buf.buffer]);this.buf=new Int16Array(320);this.i=0;
          if(!this.announced&&this.streak>=3){this.announced=true;this.port.postMessage('speech-start');}
          // 20 ms frames. Require sustained speech and a 1.6 s pause; manual stop still works.
          if(this.autoStop&&this.voiced>=10&&this.silent===80)this.port.postMessage('pause');
        }
      }
    }
    return true;
  }
}
registerProcessor('merchant-mic',Mic);
