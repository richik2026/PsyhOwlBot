const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const test = require('node:test');
const src = fs.readFileSync(require('node:path').join(__dirname,'../capture-pcm.js'),'utf8');

function capture(deviceRate, rate, samples) {
  let Processor;
  const frames=[];
  vm.runInNewContext(src,{
    sampleRate:deviceRate,
    AudioWorkletProcessor:class{constructor(){this.port={postMessage:b=>frames.push(Buffer.from(b))}}},
    registerProcessor:(_name,ctor)=>{Processor=ctor}
  });
  const proc=new Processor();
  proc.process([[new Float32Array(128).fill(1)]]);
  assert.equal(frames.length,0,'no capture before ready');
  proc.port.onmessage({data:{rate}});
  for(let i=0;i<samples.length;i+=128)proc.process([[samples.slice(i,i+128)]]);
  for(const frame of frames)assert.equal(frame.length,rate/50*2);
  const bytes=Buffer.concat(frames);
  return Array.from({length:bytes.length/2},(_,i)=>bytes.readInt16LE(i*2));
}
const tone=(rate,hz)=>Float32Array.from({length:rate},(_,i)=>.8*Math.sin(i*2*Math.PI*hz/rate));
const rms=samples=>Math.sqrt(samples.reduce((n,x)=>n+x*x,0)/samples.length);
test('native 44.1k stereo-downmixed graph input produces exact PCM16',()=>{
  const data=new Float32Array(44100).fill(.25);
  data[0]=-1;data[1]=1;data[2]=2;data[3]=-2;data[4]=NaN;
  const result=capture(44100,44100,data);
  assert.equal(result.length,44100);
  assert.deepEqual(result.slice(0,6),[-32768,32767,32767,-32768,0,8192]);
});
for(const [device,rate] of [[48000,44100],[44100,24000],[48000,24000],[48000,16000],[44100,16000]]){
  test(`one second at ${device} -> ${rate}, preserves speech tone across chunks`,()=>{
    const result=capture(device,rate,tone(device,1000));
    assert.equal(result.length,rate);
    assert.ok(rms(result.slice(1000))>17000);
    let crossings=0;
    for(let i=1;i<result.length;i++)if(result[i]>0&&result[i-1]<=0)crossings++;
    assert.ok(Math.abs(crossings-1000)<=2);
  });
}
test('downsampling attenuates out-of-band audio before decimation',()=>{
  const low=rms(capture(48000,16000,tone(48000,1000)).slice(1000));
  const high=rms(capture(48000,16000,tone(48000,12000)).slice(1000));
  assert.ok(high/low<.1,`alias ratio: ${high/low}`);
});
