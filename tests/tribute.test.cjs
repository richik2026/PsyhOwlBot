const test=require('node:test');
const assert=require('node:assert/strict');
const html=require('node:fs').readFileSync(__dirname+'/../index.html','utf8');
const status=new Function(html.slice(html.indexOf('function tributeSummary'),html.indexOf('function financeOverview'))+'return tributeSummary')();
test('approved product, disabled checkout and legacy offers are distinguished',()=>{
 const state={configured:true,products:[{code:'intro',verified:true}]};
 assert.match(status(state),/TRIBUTE_DIGITAL_CHECKOUT_ENABLED=true/);
 state.live=true;
 assert.match(status(state),/ни один/);
 state.products.push({code:'hour1',verified:true});
 assert.match(status(state),/1 из 5/);
});
