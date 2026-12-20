/* A single real audio connection. The server owns authorization and duration. */
class KrishVoice {
  constructor(callbacks){this.cb=callbacks;this.audioSources=new Set();this.closed=false;this.muted=false;this.ready=false;}
  async connect(base,auth,provider){
    this.timeout=setTimeout(()=>{if(!this.ready&&!this.closed){this.cb.error('Не удалось подключиться к Совёнку за 45 секунд. Проверь микрофон и соединение.');this.finish('error')}},45000);
    try{
      const AC=window.AudioContext||window.webkitAudioContext;
      if(!AC||!navigator.mediaDevices?.getUserMedia)throw Error('На этом устройстве микрофон недоступен. Открой Mini App в Telegram.');
      this.ctx=new AC();
      await this.ctx.resume();
      this.stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true}});
      if(this.closed){this.stream.getTracks().forEach(t=>t.stop());return}
      if(!this.ctx.audioWorklet)throw Error('Этот браузер не поддерживает голосовой разговор');
      await this.ctx.audioWorklet.addModule('./capture-pcm.js?v=8');
      if(this.closed)return;
      this.mic=this.ctx.createMediaStreamSource(this.stream);
      this.capture=new AudioWorkletNode(this.ctx,'krish-pcm');
      this.silence=this.ctx.createGain();this.silence.gain.value=0;
      this.mic.connect(this.capture);this.capture.connect(this.silence).connect(this.ctx.destination);
      this.output=this.ctx.createGain();this.output.connect(this.ctx.destination);
      this.nextAudio=this.ctx.currentTime;
      const url=new URL(base);url.protocol='wss:';url.pathname='/miniapp/user/voice';
      this.ws=new WebSocket(url);this.ws.binaryType='arraybuffer';
      this.ws.onopen=()=>this.ws.send(JSON.stringify({init_data:auth,consent:true,consent_provider:provider}));
      this.ws.onmessage=e=>{
        if(this.closed)return;
        if(typeof e.data==='string'){
          let data;try{data=JSON.parse(e.data)}catch{return}
          if(data.type==='ready'||data.type==='balance'){
            this.ready=true;clearTimeout(this.timeout);this.cb.balance(data);
          }else if(data.type==='interrupt')this.stopAudio();
          else if(data.type==='error'){this.cb.error(data.message);this.finish(data.reason||'error')}
          else if(data.type==='ended')this.finish(data.reason);
          else if(data.type==='listening'&&!this.audioSources.size)this.cb.listening();
        }else if(this.ready&&e.data instanceof ArrayBuffer)this.play(e.data);
      };
      this.ws.onerror=()=>{if(!this.closed){this.cb.error('Соединение с Совёнком недоступно');this.finish('error')}};
      this.ws.onclose=()=>{if(!this.closed)this.finish('disconnected')};
      this.capture.port.onmessage=e=>{
        if(!this.closed&&this.ready&&!this.muted&&this.ws?.readyState===WebSocket.OPEN&&this.ws.bufferedAmount<100000)
          this.ws.send(e.data);
      };
    }catch(e){if(!this.closed){this.cb.error(e.message||'Не удалось включить микрофон');this.finish('error')}}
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
  mute(value){this.muted=value;this.stream?.getAudioTracks().forEach(t=>t.enabled=!value);}
  speaker(value){if(this.output)this.output.gain.value=value?1:0;}
  finish(reason='ended'){
    if(this.closed)return;
    this.closed=true;this.ready=false;clearTimeout(this.timeout);
    if(this.ws?.readyState===WebSocket.OPEN)try{this.ws.send('end')}catch{}
    try{this.ws?.close()}catch{}
    this.stopAudio();this.stream?.getTracks().forEach(t=>t.stop());
    try{this.capture?.disconnect();this.mic?.disconnect();this.ctx?.close().catch(()=>{})}catch{}
    this.cb.ended(reason);
  }
}
