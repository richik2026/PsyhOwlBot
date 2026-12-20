/* Capture mono, little-endian PCM16 in 20 ms frames, at the agreed wire rate. */
class KrishPCM extends AudioWorkletProcessor {
  constructor(){
    super();this.active=false;
    this.port.onmessage=({data})=>{
      if(![16000,24000,44100,48000].includes(data?.rate))return;
      this.configure(data.rate);
    };
  }
  configure(rate){
    this.rate=rate;this.step=sampleRate/rate;this.phase=0;this.last=null;
    this.frame=new ArrayBuffer(rate/50*2);this.view=new DataView(this.frame);this.index=0;
    // Fourth-order Butterworth antialias filter only when reducing sample rate.
    this.filters=rate<sampleRate?[.5411961,1.306563].map(q=>{
      const w=2*Math.PI*rate*.42/sampleRate,c=Math.cos(w),a=Math.sin(w)/(2*q),d=1+a;
      return {b0:(1-c)/(2*d),b1:(1-c)/d,b2:(1-c)/(2*d),a1:-2*c/d,a2:(1-a)/d,z1:0,z2:0};
    }):[];
    this.active=true;
  }
  emit(sample){
    const value=Math.max(-1,Math.min(1,sample));
    this.view.setInt16(this.index*2,Math.round(value<0?value*32768:value*32767),true);
    if(++this.index===this.rate/50){
      this.port.postMessage(this.frame,[this.frame]);
      this.frame=new ArrayBuffer(this.rate/50*2);this.view=new DataView(this.frame);this.index=0;
    }
  }
  process(inputs){
    if(!this.active)return true;
    const channel=inputs[0]?.[0];if(!channel)return true;
    for(let i=0;i<channel.length;i++){
      let current=Number.isFinite(channel[i])?channel[i]:0;
      for(const f of this.filters){
        const y=f.b0*current+f.z1;
        f.z1=f.b1*current-f.a1*y+f.z2;f.z2=f.b2*current-f.a2*y;current=y;
      }
      if(this.step===1){this.emit(current);continue;}
      // Interpolate across render quantum boundaries, never reset phase per chunk.
      if(this.last===null){this.emit(current);this.last=current;this.phase=this.step;continue;}
      while(this.phase<=1+1e-10){
        this.emit(this.last+(current-this.last)*Math.min(1,this.phase));this.phase+=this.step;
      }
      this.phase-=1;this.last=current;
    }
    return true;
  }
}
registerProcessor('krish-pcm',KrishPCM);
