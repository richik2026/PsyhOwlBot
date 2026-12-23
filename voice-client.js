/* A single real audio connection. The server owns authorization and duration. */
class KrishVoice {
  constructor(callbacks){this.cb=callbacks;this.audioSources=new Set();this.closed=false;this.muted=false;this.ready=false;}
  async connect(base,auth,provider,consentVersion=1){
    this.timeout=setTimeout(()=>{if(!this.ready&&!this.closed){this.cb.error('Не удалось подключиться к Совёнку за 45 секунд. Проверь микрофон и соединение.');this.finish('error')}},45000);
    try{
      const AC=window.AudioContext||window.webkitAudioContext;
      if(!AC||!navigator.mediaDevices?.getUserMedia)throw Error('На этом устройстве микрофон недоступен. Открой Mini App в Telegram.');
      this.ctx=new AC({latencyHint:'interactive'});
      await this.ctx.resume();
      this.stream=await this.requestMic();
      if(this.closed){this.stream.getTracks().forEach(t=>t.stop());return}
      // Some mobile WebViews suspend the context during the permission dialog.
      if(this.ctx.state!=='running')await this.ctx.resume();
      const track=this.stream.getAudioTracks()[0];
      if(!track||track.readyState!=='live')throw Error('Микрофон недоступен.');
      if(!this.ctx.audioWorklet)throw Error('Этот браузер не поддерживает голосовой разговор');
      await this.ctx.audioWorklet.addModule('./capture-pcm.js?v=9');
      if(this.closed)return;
      this.mic=this.ctx.createMediaStreamSource(this.stream);
      this.capture=new AudioWorkletNode(this.ctx,'krish-pcm',{channelCount:1,channelCountMode:'explicit',channelInterpretation:'speakers'});
      this.silence=this.ctx.createGain();this.silence.gain.value=0;
      this.micAnalyser=this.ctx.createAnalyser();
      this.micAnalyser.fftSize=1024;this.micAnalyser.smoothingTimeConstant=.55;
      this.mic.connect(this.micAnalyser).connect(this.capture);
      this.capture.connect(this.silence).connect(this.ctx.destination);
      this.output=this.ctx.createGain();
      this.owlAnalyser=this.ctx.createAnalyser();this.owlAnalyser.fftSize=1024;
      this.output.connect(this.owlAnalyser).connect(this.ctx.destination);
      this.watchAudio();
      this.startMeters();
      this.nextAudio=this.ctx.currentTime;
      const url=new URL(base);url.protocol='wss:';url.pathname='/miniapp/user/voice';
      this.ws=new WebSocket(url);this.ws.binaryType='arraybuffer';
      // Match provider PCM directly; older servers still accept 24 kHz.
      const requestedRate=provider==='yandex'?44100:provider==='qwen'?16000:24000;
      let captureRate=24000;
      this.ws.onopen=()=>this.ws.send(JSON.stringify({init_data:auth,timezone:Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC',consent:true,consent_provider:provider,consent_version:consentVersion,capture_rate:requestedRate}));
      this.ws.onmessage=e=>{
        if(this.closed)return;
        if(typeof e.data==='string'){
          let data;try{data=JSON.parse(e.data)}catch{return}
          if(data.type==='renewing'){
            this.renewing=true;this.stopAudio();this.cb.recovery?.('recovering');return;
          }
          if(data.type==='ready'||data.type==='balance'){
            if(this.renewing){this.renewing=false;this.lastPCM=performance.now();this.cb.recovery?.('')}
            if(!this.ready){
              if(data.capture_rate!==undefined&&data.capture_rate!==requestedRate){
                this.cb.error('Не удалось согласовать формат микрофона. Обнови приложение.');this.finish('error');return;
              }
              captureRate=data.capture_rate??24000;
              this.lastPCM=performance.now();
              this.capture.port.postMessage({rate:captureRate});
            }
            this.ready=true;clearTimeout(this.timeout);this.cb.balance(data);
          }else if(data.type==='interrupt')this.stopAudio();
          else if(data.type==='safety')this.cb.safety?.();
          else if(data.type==='error'){this.cb.error(data.message);this.finish(data.reason||'error')}
          else if(data.type==='ended')this.finish(data.reason);
          else if(data.type==='listening'&&!this.audioSources.size)this.cb.listening();
        }else if(this.ready&&e.data instanceof ArrayBuffer)this.play(e.data);
      };
      this.ws.onerror=()=>{if(!this.closed){this.cb.error('Соединение с Совёнком недоступно');this.finish('error')}};
      this.ws.onclose=()=>{if(!this.closed)this.finish('disconnected')};
      this.capture.port.onmessage=e=>{
        if(this.closed||this.renewing||!this.ready||this.ws?.readyState!==WebSocket.OPEN)return;
        this.lastPCM=performance.now();
        // Never silently cut pieces of a sentence on a congested connection.
        if(this.ws.bufferedAmount+e.data.byteLength>captureRate*2*2){
          this.cb.error('Связь нестабильна, звук задерживается. Начни разговор заново.');this.finish('error');return;
        }
        try{
          // Keep the provider's VAD clock running on mute, without transmitting speech.
          this.ws.send(this.muted?new ArrayBuffer(e.data.byteLength):e.data);
        }catch{
          this.cb.error('Не удалось передать звук. Начни разговор заново.');this.finish('error');
        }
      };
    }catch(e){if(!this.closed){this.cb.error(e.message||'Не удалось включить микрофон');this.finish('error')}}
  }
  requestMic(){
    return navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true}});
  }
  watchAudio(){
    this.lastPCM=performance.now();
    this.wake=()=>this.recover();
    this.trackEvents=track=>{
      this.unwatchTrack?.();
      for(const name of ['ended','mute','unmute'])track.addEventListener(name,this.wake);
      this.unwatchTrack=()=>{for(const name of ['ended','mute','unmute'])track.removeEventListener(name,this.wake)};
    };
    this.trackEvents(this.stream.getAudioTracks()[0]);
    this.ctx.addEventListener('statechange',this.wake);
    window.addEventListener('focus',this.wake);
    window.addEventListener('pageshow',this.wake);
    document.addEventListener('visibilitychange',this.wake);
    try{window.Telegram?.WebApp?.onEvent?.('activated',this.wake)}catch{}
    this.watchdog=setInterval(this.wake,750);
    this.recover();
  }
  unwatchAudio(){
    clearInterval(this.watchdog);
    if(!this.wake)return;
    this.unwatchTrack?.();
    this.ctx.removeEventListener('statechange',this.wake);
    window.removeEventListener('focus',this.wake);
    window.removeEventListener('pageshow',this.wake);
    document.removeEventListener('visibilitychange',this.wake);
    try{window.Telegram?.WebApp?.offEvent?.('activated',this.wake)}catch{}
  }
  recover(manual=false){
    if(this.closed||this.renewing||document.hidden||!this.wake)return;
    const now=performance.now(),track=this.stream.getAudioTracks()[0];
    const paused=this.ctx.state!=='running';
    const lost=!track||track.readyState==='ended';
    if(paused)this.lastPCM=now; // No frames are expected until rendering resumes.
    const stalled=this.ready&&now-this.lastPCM>1800;
    const needsMic=!this.muted&&(lost||track.muted||stalled);
    if(!paused&&!needsMic){
      this.interruptedAt=null;
      this.retryAt=0;
      this.denied=false;
      if(this.recovery){this.recovery='';this.cb.recovery?.('')}
      return;
    }
    this.interruptedAt??=now;
    const elapsed=now-this.interruptedAt;
    const state=elapsed>2400?'tap':'recovering';
    if(this.recovery!==state){this.recovery=state;this.cb.recovery?.(state)}
    // Call resume synchronously on a user gesture even if a prior promise is pending.
    if(paused&&this.ctx.state!=='closed'&&(manual||now>=(this.nextResume||0))){
      this.nextResume=now+700;
      this.ctx.resume().catch(()=>{});
    }
    if(!needsMic||this.replacing||(!manual&&(this.denied||now<(this.retryAt||0))))return;
    // Give transient system mute and audio focus loss time to clear on their own.
    if(!manual&&!lost&&(paused||elapsed<1800))return;
    this.retryAt=now+5000;
    this.replaceMic();
  }
  async replaceMic(){
    this.replacing=true;
    let stream;
    try{
      stream=await this.requestMic();
      if(this.closed||this.muted||document.hidden)return;
      const track=stream.getAudioTracks()[0];
      if(!track||track.readyState!=='live')return;
      const mic=this.ctx.createMediaStreamSource(stream);
      mic.connect(this.micAnalyser);
      this.trackEvents(track);
      this.mic.disconnect();
      this.stream.getTracks().forEach(t=>t.stop());
      this.stream=stream;this.mic=mic;stream=null;
      this.lastPCM=performance.now();
      this.recover();
    }catch(error){
      if(error.name==='NotAllowedError'||error.name==='SecurityError')this.denied=true;
    }finally{
      stream?.getTracks().forEach(t=>t.stop());
      this.replacing=false;
    }
  }
  // Levels come from the actual microphone and rendered speaker signal,
  // not from queued chunks or the provider's speaking status.
  startMeters(){
    const micSamples=new Float32Array(this.micAnalyser.fftSize);
    const owlSamples=new Float32Array(this.owlAnalyser.fftSize);
    const spectrum=new Uint8Array(this.micAnalyser.frequencyBinCount);
    const bars=new Float32Array(39);
    let micLevel=0,owlLevel=0,last=-Infinity;
    const level=(node,samples,floor,gain)=>{
      node.getFloatTimeDomainData(samples);
      let energy=0;
      for(let i=0;i<samples.length;i++)energy+=samples[i]*samples[i];
      const rms=Math.sqrt(energy/samples.length);
      return Math.min(1,Math.sqrt(Math.max(0,rms-floor)*gain));
    };
    const smooth=(previous,target)=>previous+(target-previous)*(target>previous?.68:.27);
    const frame=now=>{
      if(this.closed)return;
      this.meterFrame=requestAnimationFrame(frame);
      if(now-last<30)return;
      last=now;
      const active=this.ready&&this.ctx.state==='running';
      const micOn=active&&!this.muted;
      const owlOn=active&&this.output.gain.value>0;
      micLevel=micOn?smooth(micLevel,level(this.micAnalyser,micSamples,.009,9)):0;
      owlLevel=owlOn?smooth(owlLevel,level(this.owlAnalyser,owlSamples,.004,6)):0;
      if(micOn)this.micAnalyser.getByteFrequencyData(spectrum);
      for(let i=0;i<bars.length;i++){
        const distance=Math.abs(i-(bars.length-1)/2)/((bars.length-1)/2);
        // Spread the live voice spectrum symmetrically around the center.
        const bin=Math.max(1,Math.round((120+distance*2350)*this.micAnalyser.fftSize/this.ctx.sampleRate));
        const spectral=(spectrum[bin]+spectrum[bin+1]+spectrum[bin+2])/765;
        const envelope=.22+.78*Math.pow(1-distance,.75);
        const target=micOn?micLevel*envelope*(.23+.77*spectral):0;
        bars[i]=micOn?smooth(bars[i],target):0;
      }
      this.cb.levels?.(bars,owlLevel);
    };
    this.meterFrame=requestAnimationFrame(frame);
  }
  play(data){
    if(!this.ctx||this.closed||!data.byteLength||data.byteLength%2)return;
    const pcm=new Int16Array(data),audio=this.ctx.createBuffer(1,pcm.length,24000),out=audio.getChannelData(0);
    for(let i=0;i<pcm.length;i++)out[i]=pcm[i]/32768;
    const source=this.ctx.createBufferSource();source.buffer=audio;source.connect(this.output);
    // Buffer a small amount on startup or underrun, then schedule consecutive
    // chunks without artificial gaps or dropping an already queued sentence.
    const now=this.ctx.currentTime;
    if(this.nextAudio-now>120){
      this.cb.error('Слишком большая задержка звука. Начни разговор заново.');
      this.finish('error');return;
    }
    if(this.nextAudio<=now+.015)this.nextAudio=now+.16;
    source.start(this.nextAudio);this.nextAudio+=audio.duration;this.audioSources.add(source);
    this.cb.speaking();source.onended=()=>{this.audioSources.delete(source);if(!this.audioSources.size)this.cb.listening()};
  }
  stopAudio(){for(const source of this.audioSources)try{source.stop()}catch{}this.audioSources.clear();if(this.ctx)this.nextAudio=this.ctx.currentTime;}
  mute(value){this.muted=value;this.stream?.getAudioTracks().forEach(t=>t.enabled=!value);this.recover();}
  speaker(value){if(this.output)this.output.gain.value=value?1:0;}
  finish(reason='ended'){
    if(this.closed)return;
    this.closed=true;this.ready=false;clearTimeout(this.timeout);
    this.unwatchAudio();
    cancelAnimationFrame(this.meterFrame);
    if(this.ws?.readyState===WebSocket.OPEN)try{this.ws.send('end')}catch{}
    try{this.ws?.close()}catch{}
    this.stopAudio();this.stream?.getTracks().forEach(t=>t.stop());
    try{this.capture?.disconnect();this.mic?.disconnect();this.micAnalyser?.disconnect();this.owlAnalyser?.disconnect();this.output?.disconnect();this.ctx?.close().catch(()=>{})}catch{}
    this.cb.ended(reason);
  }
}
