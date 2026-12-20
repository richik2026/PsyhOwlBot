const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const src=fs.readFileSync(__dirname+'/../voice-client.js','utf8');
function fixture(){
  let now=100, tick, activated,requests=0;
  const window=new EventTarget(),document=new EventTarget();
  window.Telegram={WebApp:{onEvent:(k,f)=>activated=f,offEvent:()=>activated=null}};
  const Voice=vm.runInNewContext(src+';KrishVoice',{window,document,performance:{now:()=>now},
    setInterval:f=>tick=f,clearInterval:()=>tick=null,clearTimeout,cancelAnimationFrame:()=>{},WebSocket:{OPEN:1}});
  const states=[],v=new Voice({recovery:s=>states.push(s),ended:()=>{}});
  function stream(){
    const t=Object.assign(new EventTarget(),{readyState:'live',muted:false,stop(){this.readyState='ended'}});
    return {getTracks:()=>[t],getAudioTracks:()=>[t]};
  }
  const socket={readyState:1,send(){},close(){}};
  v.ctx=Object.assign(new EventTarget(),{state:'running',calls:0,async resume(){this.calls++},
    async close(){},createMediaStreamSource:()=>({connect(){},disconnect(){}})});
  v.stream=stream();v.ws=socket;v.ready=true;v.mic={disconnect(){}};
  v.requestMic=async()=>{requests++;return stream()};
  v.watchAudio();
  return {v,states,socket,document,window,stream,track:v.stream.getTracks()[0],requests:()=>requests,
    advance(ms){now+=ms;tick?.()},activated:()=>activated};
}
test('interruption, gesture fallback, resume with same socket',()=>{
  const f=fixture();f.v.ctx.state='interrupted';f.v.ctx.dispatchEvent(new Event('statechange'));
  assert.equal(f.v.ctx.calls,1);f.advance(2600);assert.equal(f.states.at(-1),'tap');
  f.v.recover(true);assert.equal(f.v.ctx.calls,3);
  f.v.ctx.state='running';f.v.lastPCM=2700;f.activated()();
  assert.equal(f.states.at(-1),'');assert.equal(f.v.ws,f.socket);assert.equal(f.requests(),0);
});
test('short system mute recovers without reacquisition',()=>{
  const f=fixture();f.track.muted=true;f.track.dispatchEvent(new Event('mute'));f.advance(500);
  f.track.muted=false;f.track.dispatchEvent(new Event('unmute'));
  assert.equal(f.requests(),0);assert.equal(f.states.at(-1),'');
});
test('ended mic reattached once after returning to foreground',async()=>{
  const f=fixture();f.document.hidden=true;f.track.stop();f.track.dispatchEvent(new Event('ended'));
  assert.equal(f.requests(),0);f.document.hidden=false;f.window.dispatchEvent(new Event('pageshow'));f.activated()();
  await new Promise(setImmediate);assert.equal(f.requests(),1);assert.equal(f.v.ws,f.socket);
  assert.equal(f.v.stream.getTracks()[0].readyState,'live');assert.equal(f.v.closed,false);
});
test('manual mute persists across focus changes',()=>{
  const f=fixture();f.v.mute(true);f.track.stop();f.advance(5000);f.activated()();
  assert.equal(f.requests(),0);assert.equal(f.track.enabled,false);
});
test('late microphone release after explicit hangup',async()=>{
  const f=fixture();let done;f.v.requestMic=()=>new Promise(r=>done=r);
  f.track.stop();f.advance(50);f.v.finish();const late=f.stream();done(late);await new Promise(setImmediate);
  assert.equal(late.getTracks()[0].readyState,'ended');assert.equal(f.activated(),null);
});
test('stalled worklet frames request a fresh source',async()=>{
  const f=fixture();f.advance(2000);f.advance(2100);await new Promise(setImmediate);
  assert.equal(f.requests(),1);assert.equal(f.v.ws,f.socket);
});
