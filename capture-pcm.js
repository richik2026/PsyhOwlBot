/* AudioWorklet: resample the device stream to mono 24 kHz PCM16. */
class KrishPCM extends AudioWorkletProcessor {
  constructor(){super();this.step=sampleRate/24000;this.phase=0;this.last=0;this.frame=new Int16Array(480);this.index=0;}
  process(inputs){
    const channel=inputs[0]?.[0];if(!channel)return true;
    for(let i=0;i<channel.length;i++){
      const current=channel[i];
      while(this.phase<=1){
        const value=Math.max(-1,Math.min(1,this.last+(current-this.last)*this.phase));
        this.frame[this.index++]=value<0?value*32768:value*32767;
        if(this.index===480){const frame=this.frame;this.port.postMessage(frame.buffer,[frame.buffer]);this.frame=new Int16Array(480);this.index=0;}
        this.phase+=this.step;
      }
      this.phase-=1;this.last=current;
    }
    return true;
  }
}
registerProcessor('krish-pcm',KrishPCM);
