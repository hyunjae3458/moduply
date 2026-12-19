const fs = require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict');
const html=fs.readFileSync('public/index.html','utf8');
const js=fs.readFileSync('public'+html.match(/src="([^"]+\.js)"/)[1],'utf8');
const store=js.slice(js.indexOf('function createLabStream'),js.indexOf('const r5=cn('));
assert(store.length>1000);
assert(!js.includes('v||await f(a.accessToken)'));
assert(js.includes('[a?.accessToken,f,g,m]'));
let calls=0,passed=0;
function fixture() {
 const events=[],timers=new Set(),state={};
 const clock={setTimeout:(fn,ms)=>{const t={fn,ms};timers.add(t);return t},clearTimeout:t=>timers.delete(t)};
 class Source {
   constructor(url,opts) {assert.equal(url,'/api/sse');this.opts=opts;this.handlers={};events.push(this);calls++}
   addEventListener(k,v){this.handlers[k]=v}
   removeEventListener(k,v){if(this.handlers[k]===v)delete this.handlers[k]}
   close(){this.closed=true}
 }
 const api=vm.runInNewContext(store+';createLabStream',clock)(o=>Object.assign(state,o), Source);
 const tick=(min)=>{assert.equal(timers.size,1);const [t]=timers;timers.delete(t);assert(t.ms>=min&&t.ms<min+500);t.fn()};
 return {api,state,timers,events,tick};
}
function test(label,fn){fn(fixture());passed++;console.log('PASS',label)}
for (const status of [400,401,403,404,405])test('permanent '+status,({api,state,events,timers})=>{
 api.connect('a');assert(!state.isConnected);events[0].onerror({status});
 for(let i=0;i<1000;i++)api.connect('a');
 assert.equal(events.length,1);assert(events[0].closed);assert.equal(timers.size,0);
 api.connect('b');assert.equal(events.length,2)
});
for (const status of [0,408,429,503])test('bounded retries '+status,({api,events,timers,tick})=>{
 api.connect('a');
 for(let i=0;i<5;i++){events[i].onopen();events[i].onerror({status});tick(status===429?30000:1000*2**i)}
 events[5].onerror({status});assert.equal(timers.size,0);assert.equal(events.length,6);
});
test('subscriptions survive reconnect',({api,events,state,tick})=>{
 let n=0;api.subscribe('notifications',()=>n++);api.connect('a');events[0].onopen();assert(state.isConnected);
 events[0].handlers.notifications({data:'{}',lastEventId:'42'});events[0].onerror({});tick(1000);
 assert.equal(events[1].opts.headers['Last-Event-ID'],'42');events[1].onopen();events[1].handlers.notifications({data:'{}'});assert.equal(n,2);
 api.unsubscribe('notifications');assert(!events[1].handlers.notifications);
 tick(60000);events[1].onerror({});tick(1000);
});
test('logout cancels retry',({api,events,timers})=>{api.connect('a');events[0].onerror({});api.disconnect();assert.equal(timers.size,0)});
test('stale callback cannot restart previous session',({api,events,timers})=>{
 api.connect('old');const stale=events[0].onerror;api.connect('new');stale({status:503});
 assert.equal(timers.size,0);assert(events[0].closed);assert.equal(events[1].opts.headers.Authorization,'Bearer new');
});
console.log(passed,'tests passed');
