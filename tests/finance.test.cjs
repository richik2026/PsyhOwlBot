const test=require('node:test');
const assert=require('node:assert/strict');
const html=require('node:fs').readFileSync(__dirname+'/../index.html','utf8');
const h=(tag,props,...children)=>({tag,props,children});
const overview=new Function('h',html.slice(html.indexOf('function financeOverview('),html.indexOf('const homeArt='))+'return financeOverview')(h);
const sample={scope:'all',estimated_fee_percent:'10',estimated_rub_per_minute:'6',totals:{
  currencies:[{currency:'RUB',gross:599,refunds:100,net:499}],payment_count:2,payer_count:1,
  user_count:4,spoken_seconds:630,call_count:2,caller_count:1,refund_count:1,
  estimated_margin_rub:'386.10',estimated_fee_rub:'49.90',voice_cost_rub:'63'}};
function render(data){return JSON.stringify(overview(data))}
test('project ledger shows signed margin, actual minutes, gross, refunds and net',()=>{
 const view=render(sample);
 for(const label of ['Итоги проекта','+386,1 ₽','10 мин 30 с','599 ₽','100 ₽','499 ₽','49,9 ₽','63 ₽'])assert.ok(view.includes(label),label);
 assert.doesNotMatch(view,/NaN/);
});
test('scoped losses and payments in different currencies',()=>{
 const data=structuredClone(sample);
 data.scope='referrals';
 data.totals.estimated_margin_rub='-150';
 assert.match(render(data),/Твои приглашённые.*loss.*-150 ₽/);
 data.totals.estimated_margin_rub=null;
 data.totals.currencies.push({currency:'XTR',gross:50,refunds:0,net:50});
 assert.match(render(data),/Разные валюты.*599 ₽ · 50 XTR/);
});
test('admins see project totals above their own referrals',()=>{
 const view=render({...sample,scope:'referrals',totals_scope:'all'});
 assert.match(view,/Итоги проекта.*386,1 ₽/);
 assert.doesNotMatch(view,/Твои приглашённые/);
});
