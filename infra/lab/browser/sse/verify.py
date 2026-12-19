"""Verify auth, static assets, SSE and health without printing credentials."""
import json, re, hashlib, sys, time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,build_opener,HTTPRedirectHandler,ProxyHandler
from urllib.error import HTTPError
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args): return None
open_url=build_opener(ProxyHandler({}),NoRedirect()).open
base=sys.argv[1]
public='https://agents.moduply.co.kr'
root=Path(__file__).resolve().parent
if base not in ['http://127.0.0.1:18081', public]: raise ValueError('Invalid destination')
def check(ok,msg):
    if not ok:raise RuntimeError(msg)
def req(route, data=None, token=None, timeout=8):
    h={'Origin':public,'Host':'agents.moduply.co.kr'}
    if token:h['Authorization']='Bearer '+token
    return open_url(Request(base+route,headers=h,data=data),timeout=timeout)
def expect(route,status,data=None):
    try:
        with req(route,data) as res:actual=res.status
    except HTTPError as err:actual=err.code
    check(actual==status,route+' HTTP '+str(actual))
for attempt in range(12):
    try:
        with req('/sign-in') as r:html=r.read()
        if html==(root/'public/index.html').read_bytes():break
    except OSError:pass
    time.sleep(2)
else:raise RuntimeError('New index not served')
asset=re.search(r'src="(/assets/index-lab-[a-f0-9]+\.js)"',html.decode()).group(1)
with req(asset) as r:
    check('javascript' in r.headers.get_content_type(),'JS mime')
    check(r.read()==(root/'public'/asset[1:]).read_bytes(),'JS mismatch')
expect('/actuator/prometheus',404)
expect('/api/users',403,b'')
expect('/api/sse',401)
expect('/api/sse',405,b'')
print(base,'static assets and route restrictions passed',flush=True)
accounts=Path.home()/'lab/infra/lab/browser/accounts.json'
pw=json.loads(accounts.read_text())['botbird']
body=urlencode({'username':'botbird@lab.invalid','password':pw}).encode()
with req('/api/auth/sign-in',body) as r:jwt=json.load(r)['accessToken']
with req('/api/contents?limit=20&sortBy=createdAt&sortDirection=DESCENDING',token=jwt) as r:
    check(isinstance(json.load(r)['data'],list),'contents unavailable')
with req('/api/sse',token=jwt,timeout=45) as r:
    check(r.status==200 and r.headers.get_content_type()=='text/event-stream','invalid stream')
    events=set()
    end=time.monotonic()+45
    needed={'connect','heartbeat'} if base==public else {'connect'}
    while time.monotonic()<end:
        line=r.readline(8192)
        if not line: break
        if line.startswith(b'event:'):
            events.add(line[6:].strip().decode())
        if needed<=events: break
    check(needed<=events,'missing event or heartbeat')
    print('SSE 200 OK',sorted(needed),flush=True)
