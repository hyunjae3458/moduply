// Offline control-flow checks only. No k6 execution or network.
const {readFileSync} = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = readFileSync(__dirname+'/lab-baseline.js','utf8')
  .replace(/^import .*$/gm,'').replace('export default function (tokens)', 'function run(tokens)')
  .replaceAll('export ','');
const calls = {};
let status = 200;
class Metric { add() {} }
const context = vm.createContext({
  __ENV:{MODE:'C', APPROVED:'isolated', LAB_EMAIL_1:'fixture', LAB_PASSWORD:'fixture'},
  http:{
    CookieJar:class {},
    post(){return {status:200,timings:{duration:2},json:()=> 'fixture'};},
    get(path,options){
      const name = options.tags.name;
      calls[name] = (calls[name] || 0)+1;
      return {status,timings:{duration:1},body:new ArrayBuffer(1),
        json:()=>name==='detail'?{id:'item'}:{data:[{id:'item'}]}};
    },
  },
  sleep(){},Counter:Metric,Trend:Metric,Rate:Metric,
  exec:{vu:{},test:{abort(message){throw Error(message);}}},
});
vm.runInContext(source,context);
for(let i=1;i<=4;i++){
  context.exec.vu.idInTest=i;
  context.run(context.setup());
}
assert.deepEqual(calls,{contents:45,detail:16,playlists:37,conversations:14});
for (status of [401,403]) assert.throws(()=>context.run([]),/Authentication rejected/);
context.__ENV.APPROVED='';
assert.throws(()=>context.setup(),/Approval required/);
assert.throws(()=>vm.runInNewContext(source,{__ENV:{MODE:'D',BASE_URL:'https://agents.moduply.co.kr'}}),/isolated/);
console.log('Offline checks passed');

// Stage B distributes successive starts over accounts without sharing login cookies.
const fixture = {...context, __ENV:{MODE:'B', APPROVED:'isolated', USERS:'4', RPS:'8', TARGET:'playlists'},
  exec:{...context.exec, scenario:{iterationInTest:0}}};
const jars = new Set();
const observed = [];
for (let i=1; i<=4; i++) {
  fixture.__ENV['LAB_EMAIL_'+i]='fixture'+i;
  fixture.__ENV['LAB_PASSWORD_'+i]='mock'+i;
}
fixture.http = {...context.http,
  post(url,form,params){
    jars.add(params.jar);
    const i=jars.size;
    assert.equal(form.username,'fixture'+i);
    assert.equal(form.password,'mock'+i);
    return {status:200,timings:{duration:1},json:()=> 'token'+i};
  },
  get(url,params){
    assert.match(url,/^http:\/\/127[.]0[.]0[.]1:8080\/api\/playlists[?]/);
    observed.push(params.headers.Authorization);
    return {status:200,timings:{duration:1},body:new ArrayBuffer(1),json:()=>({data:[]})};
  }};
vm.runInNewContext(source,fixture);
const tokens=fixture.setup();
for(let i=0;i<=480;i++){
  fixture.exec.scenario.iterationInTest=i;
  fixture.run(tokens);
}
assert.equal(jars.size,4);
assert.deepEqual(observed, Array.from({length:480},(_,i)=>'Bearer token'+(i%4+1)));
console.log('Stage B offline checks passed');

for (const rate of [10,20,30]) {
  const extended = {...fixture, __ENV:{...fixture.__ENV, RPS:String(rate)}};
  vm.runInNewContext(source,extended);
  observed.length=0;
  for(let i=0;i<=60*rate;i++){
    extended.exec.scenario.iterationInTest=i;
    extended.run(tokens);
  }
  assert.equal(observed.length,60*rate);
  assert.throws(()=>vm.runInNewContext(source,{__ENV:{...extended.__ENV,TARGET:'contents'}}),/Invalid rate/);
}
assert.throws(()=>vm.runInNewContext(source,{__ENV:{...fixture.__ENV,RPS:'40'}}),/Invalid rate/);
console.log('Extended stage B checks passed');

const sortEnv = {...fixture.__ENV,PLAYLIST_SORT:'subscribeCount'};
const sorted = {...fixture, __ENV:sortEnv, http:{...fixture.http,get(url,params){
  assert.match(url,/sortBy=subscribeCount$/);
  return fixture.http.get(url,params);
}}};
vm.runInNewContext(source,sorted);
sorted.exec.scenario.iterationInTest=0;
sorted.run(tokens);
assert.throws(()=>vm.runInNewContext(source,{__ENV:{...sortEnv,BASE_URL:'https://agents.moduply.co.kr'}}),/isolated playlist sort/);
