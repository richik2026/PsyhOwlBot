const test=require('node:test');
const assert=require('node:assert/strict');
const html=require('node:fs').readFileSync(__dirname+'/../index.html','utf8');
const Actions=new Function('h','crypto','duration',
  html.slice(html.indexOf('const timePacks='),html.indexOf('const legacyPlans='))+
  'return class {'+html.slice(html.indexOf(' confirmUserAction='),html.indexOf(' userStatsScreen='))+'}'
)((type,props,...children)=>({type,props,children}),require('node:crypto'),String);
function make(){
  const view=new Actions();
  view.state={statsData:{can_manage:true,offset:25},page:'adminusers',statsApplied:'Анна'};
  view.setState=patch=>Object.assign(view.state,patch);
  view.toast=()=>{};
  view.loadUserStats=async(...args)=>{view.refresh=args};
  return view;
}
const user={telegram_id:'12345',name:'Анна'};
test('actions only for owner, no duplicate promotion for admins',()=>{
  const view=make();
  assert.equal(view.userActions({...user,is_admin:true}).children[1],null);
  view.state.statsData.can_manage=false;
  assert.equal(view.userActions(user),null);
});
test('grant requires selection and retries the same operation on timeout',async()=>{
  const view=make(),requests=[];
  view.adminRequest=async(endpoint,payload)=>{
    requests.push({endpoint,payload});
    if(requests.length===1)throw Error('timeout');
    return {ok:true,seconds:43200};
  };
  view.userActions(user).children[0].props.onClick();
  await view.confirmUserAction();
  assert.equal(requests.length,0);
  const select=view.userActions(user).children[1];
  assert.equal(select.children.length,6);
  select.props.onChange({target:{value:'hour12'}});
  await Promise.all([view.confirmUserAction(),view.confirmUserAction()]);
  assert.equal(requests.length,1);
  await view.confirmUserAction();
  assert.deepEqual(requests[0],requests[1]);
  assert.equal(requests[0].payload.plan,'hour12');
  assert.equal(requests[0].payload.telegram_id,'12345');
  assert.deepEqual(view.refresh,[25,'Анна',true]);
});
test('promotion waits for confirmation on the selected row',async()=>{
  const view=make();
  let request;
  view.adminRequest=async(...args)=>{request=args;return {ok:true}};
  view.userActions(user).children[1].props.onClick();
  assert.equal(request,undefined);
  await view.userActions(user).children.at(-1).props.onClick();
  assert.deepEqual(request,['add',{telegram_id:'12345'}]);
});

test('each voice pack shows its actual expiry in benefits and checkout',()=>{
  const packs=new Function(html.slice(html.indexOf('const timePacks='),html.indexOf('const legacyPlans='))+'return timePacks')();
  assert.deepEqual(packs.map(p=>p.limited),[true,true,false,false,false]);
  for(const p of packs){
    assert.match(p.period,p.limited?/30 дней/:/Без срока действия/);
    assert.match(p.features[0],p.limited?/30 дней/:/не сгорают/);
  }
});
