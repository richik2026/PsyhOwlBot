const test = require('node:test');
const assert = require('node:assert/strict');
const html = require('node:fs').readFileSync(__dirname+'/../index.html','utf8');
const Chat = new Function('return class {'+html.slice(html.indexOf(' send=async()=>'),html.indexOf(' openMemory='))+'}')();
function setup(){
  const view = new Chat();
  view.state={draft:'Привет!',account:{chat_available:true},prefs:{messages:[]}};
  view.setState=fn=>Object.assign(view.state, typeof fn==='function'?fn(view.state):fn);
  return view;
}
test('show pending message once and send bounded recent turns',async()=>{
  const view=setup();
  let resolve, payload;
  view.request=(path,body)=>{payload=body;return new Promise(r=>resolve=r)};
  const sending=view.send();
  assert.equal(view.state.pendingText,'Привет!');
  assert.deepEqual(payload.history,[]);
  resolve({text:'Привет, Анна!'});
  await sending;
  assert.equal(view.state.pendingText,'');
  assert.equal(view.state.prefs.messages.length,2);
  view.state.prefs.messages.unshift(...Array(14).fill({who:'me',text:'ранее'}));
  view.state.draft='Как дела?';
  const next=view.send();
  assert.equal(payload.history.length,12);
  assert.deepEqual(payload.history.at(-1),{who:'owl',text:'Привет, Анна!'});
  resolve({text:'Хорошо'});
  await next;
});
test('failed request restores the draft without inventing a reply',async()=>{
  const view=setup();
  view.request=async()=>{throw Error('offline')};
  view.toast=()=>{};
  await view.send();
  assert.equal(view.state.draft,'Привет!');
  assert.equal(view.state.chatBusy,false);
  assert.deepEqual(view.state.prefs.messages,[]);
});
