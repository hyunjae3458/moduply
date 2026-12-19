import hashlib, re, sys
from pathlib import Path
root=Path(__file__).resolve().parent
assets=Path(sys.argv[1]) if len(sys.argv)>1 else Path.home()/'moduply/src/main/resources/static'
out=root/'public'
(out/'assets').mkdir(exist_ok=True, parents=True)
old='index-BT-MLJSc.js'
js=(assets/'assets'/old).read_bytes()
if hashlib.sha256(js).hexdigest()!=(root/'bundle.sha256').read_text().strip():
    sys.exit('Unexpected frontend build. Review before patching.')
s=js.decode()
def replace_block(s,left,right,value):
    if s.count(left)!=1: raise ValueError(left)
    i=s.index(left)
    return s[:i]+value+s[s.index(right,i):]
s=replace_block(s,'const r5=cn((t,r)=>({eventSource:null',',uN="data:', '\n'+(root/'store.js').read_text()+'\nconst r5=cn(set=>createLabStream(set,Xy.EventSourcePolyfill))')
s=replace_block(s,'x.useEffect(()=>a?.accessToken?((async()=>{v||await f(a.accessToken)', ';const C=async()=>{await i()', '''x.useEffect(()=>{
 if(!a?.accessToken)return;
 g("notifications",E=>eu.getState().add(E));
 f(a.accessToken);
 return ()=>{m("notifications");r5.getState().disconnect()};
},[a?.accessToken,f,g,m])''')
# This read-only public lab does not expose STOMP publishing. Avoid SockJS retries.
start='const c="",u=new FD('
if s.count(start)!=1: raise ValueError('SockJS client changed')
s=s.replace(start,'if(location.hostname==="agents.moduply.co.kr"){t({isConnecting:false});return;}'+start)
if s.count('createLabStream')!=2: raise ValueError('Store mismatch')
name='index-lab-'+hashlib.sha256(s.encode()).hexdigest()[:16]+'.js'
html=(assets/'index.html').read_text()
if html.count(old)!=1: raise ValueError('Unexpected index')
(out/'assets'/name).write_text(s)
(out/'index.html').write_text(html.replace(old,name))
print(name)
