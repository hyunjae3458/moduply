// One invocation per plateau. Credentials stay in the load generator environment.
import http from 'k6/http';
import exec from 'k6/execution';
import { sleep } from 'k6';
import { Counter, Rate, Trend } from 'k6/metrics';

const mode = __ENV.MODE || 'A';
const target = __ENV.TARGET || 'contents';
const origin = __ENV.BASE_URL || 'http://127.0.0.1:8080';
const routes = ['contents', 'playlists', 'conversations'];
const rate = Number(__ENV.RPS || 1);
const users = Number(__ENV.USERS || 1);
const journey = mode === 'C';
const local = /^http:\/\/(127\.0\.0\.1|localhost|host\.docker\.internal):[0-9]+$/.test(origin);
if (!local && origin !== 'https://agents.moduply.co.kr') throw Error('Unexpected host');
if (!['A','B','C','D'].includes(mode) || !routes.includes(target)) throw Error('Invalid scenario');
const extended = mode === 'B' && target === 'playlists' && users === 4;
const rates = extended ? [1,2,4,8,10,20,30] : [1,2,4,8];
if (!rates.includes(rate) || ![1,2,4].includes(users)) throw Error('Invalid rate or users');
if (mode === 'D' && !local) throw Error('D requires an isolated local deployment');
const playlistSort = __ENV.PLAYLIST_SORT || 'updatedAt';
if (playlistSort !== 'updatedAt' && !(local && extended && playlistSort === 'subscribeCount'))
  throw Error('Invalid isolated playlist sort');
const okMs = new Trend('read_success_ms', true);
const failedMs = new Trend('read_failure_ms', true);
const loginMs = new Trend('login_ms', true);
const errors = new Rate('read_failed');
const reads = new Counter('read_requests');
const successes = new Counter('successful_reads');
const bytes = new Trend('response_body_bytes');
const items = new Trend('page_items');
const related = new Trend('playlist_content_items');
const thresholds = {
  read_failed: [{threshold: 'rate<0.01', abortOnFail: true, delayAbortEval: '15s'}],
  read_success_ms: [{threshold: 'p(95)<500', abortOnFail: true, delayAbortEval: '15s'}],
};
if (!journey) thresholds.dropped_iterations = ['count==0'];
for (const route of journey ? [...routes, 'detail'] : [target]) {
  thresholds['read_success_ms{route:' + route + '}'] = ['p(95)<500'];
}
export const options = {
  maxRedirects: 0, setupTimeout: '30s',
  systemTags: ['method','name','status','scenario','expected_response'],
  summaryTrendStats: ['avg','med','p(95)','p(99)','max','count'],
  scenarios: { baseline: journey
    ? {executor:'per-vu-iterations', vus:4, iterations:1, maxDuration:'5m', gracefulStop:'0s'}
    : {executor:'constant-arrival-rate', rate, timeUnit:'1s', duration:'60s',
       preAllocatedVUs:rate, maxVUs:rate, gracefulStop:'5s'} },
  thresholds,
};

function accountPassword(index) {
  return __ENV['LAB_PASSWORD_' + index] || __ENV.LAB_PASSWORD;
}

function login(index) {
  const res = http.post(origin + '/api/auth/sign-in',
    {username: __ENV['LAB_EMAIL_' + index], password: accountPassword(index)},
    {jar:new http.CookieJar(), tags:{name:'login', phase:'auth'}, timeout:'5s'});
  loginMs.add(res.timings.duration);
  if (res.status !== 200) exec.test.abort('Login failed: ' + res.status);
  let token;
  try { token = res.json('accessToken'); } catch (_) { /* no body logs */ }
  if (!token) exec.test.abort('Missing access token');
  return token;
}

export function setup() {
  if (__ENV.APPROVED !== (local ? 'isolated' : 'lab')) exec.test.abort('Approval required');
  for (let i=1; i<=users; i++) {
    if (!accountPassword(i)) exec.test.abort('Missing credentials');
  }
  const accounts = Array.from({length:users}, (_,i) => __ENV['LAB_EMAIL_' + (i+1)]);
  if (accounts.some(x => !x) || new Set(accounts).size !== users) exec.test.abort('Check accounts');
  if (journey) return [];
  return accounts.map((_,i) => login(i+1));
}

function read(route, token, id) {
  const path = route === 'detail' ? 'contents/' + id :
    route + '?limit=20&sortDirection=DESCENDING&sortBy=' +
      (route === 'playlists' ? playlistSort : 'createdAt');
  const res = http.get(origin + '/api/' + path, {
    headers:{Authorization:'Bearer ' + token}, timeout:'5s',
    tags:{name:route, phase:'read'}, responseType:'binary',
  });
  const tags = {route, status:String(res.status)};
  reads.add(1,tags);
  let body;
  if (res.status === 200) {
    try { body = res.json(); } catch (_) { /* distinguish HTML fallbacks */ }
  }
  const valid = route === 'detail' ? body?.id === id : Array.isArray(body?.data);
  errors.add(!valid,tags);
  if (!valid) {
    failedMs.add(res.timings.duration,tags);
    if ([401,403].includes(res.status)) exec.test.abort('Authentication rejected');
    if (!res.status || res.status >= 500 || res.status === 200) exec.test.abort('Invalid response');
    return null;
  }
  okMs.add(res.timings.duration,tags);
  successes.add(1,tags);
  bytes.add(res.body.byteLength,tags);
  if (route !== 'detail') items.add(body.data.length,tags);
  if (route === 'playlists') {
    related.add(body.data.reduce((sum, row) => sum + (row.contents?.length || 0),0),tags);
  }
  return body;
}

export default function (tokens) {
  if (!journey) {
    if (exec.scenario.iterationInTest >= 60 * rate) return;
    read(target,tokens[exec.scenario.iterationInTest % users]);
    return;
  }
  const vu = exec.vu.idInTest;
  const token = login(1 + (vu-1) % users);
  // Across four sessions: 45 lists, 16 details, 37 playlists, 14 conversations.
  for (let i=0; i<11+(vu===1 ? 1 : 0); i++) {
    sleep(4 + Math.random()*4);
    const list = read('contents',token);
    if (i%3===0 && i<10) {
      const id = list?.data?.[i]?.id || list?.data?.[0]?.id;
      if (!id) exec.test.abort('Missing content fixture');
      sleep(4 + Math.random()*4);
      read('detail',token,id);
    }
    if (i<9+(vu===2 ? 1 : 0)) {
      sleep(4 + Math.random()*4);
      read('playlists',token);
    }
    if (i<3+(vu>=3 ? 1 : 0)) {
      sleep(4 + Math.random()*4);
      read('conversations',token);
    }
  }
}
