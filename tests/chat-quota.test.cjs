const test=require('node:test');
const assert=require('node:assert/strict');
const html=require('node:fs').readFileSync(__dirname+'/../index.html','utf8');
const Chat=new Function('return class {'+html.slice(html.indexOf(' send=async()=>'),html.indexOf(' openMemory='))+'}')();
test('chat updates replies without spending voice time; retains drafts on exhaustion',async()=>{
  const view=new Chat();
  view.state={account:{chat_available:true,chat_remaining:1,remaining_seconds:600},prefs:{messages:[]},draft:'Вопрос'};
  view.setState=p=>Object.assign(view.state,typeof p==='function'?p(view.state):p);
  view.request=async()=>({text:'Ответ',chat_remaining:0});
  await view.send();
  assert.equal(view.state.account.chat_remaining,0);
  assert.equal(view.state.account.remaining_seconds,600);
  view.state.draft='Другой вопрос';
  view.refreshProfile=()=>{};
  view.request=async()=>{throw {status:402}};
  await view.send();
  assert.equal(view.state.draft,'Другой вопрос');
  assert.equal(view.state.prefs.messages.length,2);
});
