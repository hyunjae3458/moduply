#!/usr/bin/env bash
# 개인 lab에서 대시보드 한 개만 갱신한다. 기본 동작은 읽기 전용 검증이다.
set -euo pipefail
cd "$(dirname "$0")/.."
mode=${1:---check}
case "$mode" in --check|--apply) ;; *) echo 'Usage: bash monitoring/deploy-lab-dashboard.sh [--check|--apply] [--prompt]' >&2; exit 2;; esac
[[ $# -le 2 && ( -z ${2:-} || $2 == --prompt ) ]] || exit 2
host=$(terraform -chdir=infra/terraform output -raw host)
key=${LAB_KEY:-$HOME/.ssh/moduply-lab}
[[ -r "$key" && "$host" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]
python3 -m json.tool monitoring/dashboards/lab.json >/dev/null
# 인증 정보는 SSH 표준입력의 첫 줄로만 보내고 코드·인자·파일에 넣지 않는다.
{
if [[ ${2:-} == --prompt ]]; then
    python3 -c '
import getpass, json, sys, warnings
warnings.simplefilter("error", getpass.GetPassWarning)
if not sys.stdin.isatty():
    sys.exit("터미널에서 실행하세요.")
print("Grafana 사용자명 [admin] ", end="", file=sys.stderr, flush=True)
user = sys.stdin.readline().strip() or "admin"
password = getpass.getpass("Grafana 현재 비밀번호 (표시되지 않음) ")
if not password or ":" in user:
    sys.exit("로그인 정보를 확인하세요.")
print(json.dumps([user, password]))
'
else
    printf 'null\n'
fi
cat <<'PY'
import base64, hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile, time
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError
from urllib.parse import urlencode
root = pathlib.Path.home() / 'lab'
path = root / 'monitoring/dashboards/lab.json'
original = path.read_bytes()
digest = lambda b: hashlib.sha256(b).hexdigest()
if path.is_symlink() or digest(original) != 'c21fc4dfe9c3d1d10c7c77ea381488222f9b199e40353caa12abaf0de4fe095c':
    sys.exit('서버 원본이 백업과 다릅니다. 병합 전까지 중단합니다.')
new = base64.b64decode('''
PY
base64 < monitoring/dashboards/lab.json
cat <<'PY'
''')
board = json.loads(new)
if board['uid'] != 'moduply-lab':
    sys.exit('대시보드 UID 불일치')
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None
opener = build_opener(ProxyHandler({}), NoRedirect())
def get(port, route):
    req = Request('http://127.0.0.1:'+str(port)+route)
    if port == 3000 and route != '/api/health':
        req.add_header('Authorization', 'Basic '+auth)
    try:
        with opener.open(req, timeout=12) as res:
            return json.load(res)
    except HTTPError as e:
        if port == 3000 and e.code == 401:
            sys.exit('Grafana 인증 거절(401). 현재 Grafana 계정으로 --prompt 옵션을 사용하세요. 이미 입력했다면 계정 또는 Basic 인증 허용 여부를 확인하세요.')
        if port == 3000 and e.code == 403:
            sys.exit('Grafana 조회 권한 부족(403). 대시보드와 데이터 소스 조회 권한을 확인하세요.')
        raise
if login is None:
    runtime=subprocess.run(['sudo','-n','docker','compose','exec','-T','grafana','printenv','GF_SECURITY_ADMIN_PASSWORD'],
                           cwd=root/'infra/lab',capture_output=True,stdin=subprocess.DEVNULL)
    if runtime.returncode or not runtime.stdout.strip():
        sys.exit('Grafana 초기 설정을 확인할 수 없습니다. --prompt 옵션을 사용하세요.')
    login=['admin',runtime.stdout.decode().rstrip('\n')]
auth = base64.b64encode(':'.join(login).encode()).decode()
def current():
    result = get(3000, '/api/dashboards/uid/moduply-lab')
    if not result['meta'].get('provisioned'):
        raise RuntimeError('파일 프로비저닝을 확인할 수 없습니다.')
    return result['dashboard']
def signature(d):
    return {p['id']:(p['title'],p.get('fieldConfig',{}).get('defaults',{}).get('unit'),
                     [t['expr'] for t in p.get('targets',[])]) for p in d['panels']}
def health():
    if get(3000,'/api/health')['database'] != 'ok':
        raise RuntimeError('Grafana health')
    targets=get(9090,'/api/v1/targets?state=active')['data']['activeTargets']
    if not {'host','moduply'} <= {t['labels']['job'] for t in targets if t['health']=='up'}:
        raise RuntimeError('Prometheus targets')
health()
if signature(current()) != signature(json.loads(original)):
    sys.exit('Grafana의 대시보드와 서버 파일이 다릅니다.')
if any(ds['type']=='cloudwatch' for ds in get(3000,'/api/datasources')):
    sys.exit('CloudWatch 연결 상태가 달라졌습니다. 패널을 재검토하세요.')
for window in ('5m','1h'):
    n=0
    for panel in board['panels']:
        for target in panel.get('targets',[]):
            expr=target['expr'].replace('${window}',window)
            result=get(9090,'/api/v1/query?'+urlencode({'query':expr}))
            if result.get('status')!='success' or result.get('warnings'):
                raise RuntimeError((window,panel['id'],target['refId']))
            n+=1
    print(window,n,'queries OK')
if sys.argv[1] == '--check':
    sys.exit(0)
backupdir=root/'monitoring/backups'
backupdir.mkdir(exist_ok=True)
backup=backupdir/('lab-'+str(time.time_ns())+'.json')
with backup.open('xb') as f:
    f.write(original)
if backup.read_bytes()!=original:
    sys.exit('백업 검증 실패')
print('backup',backup.name,flush=True)
def replace(data,expected):
    with tempfile.NamedTemporaryFile(dir=path.parent.parent,delete=False) as f:
        tmp=pathlib.Path(f.name)
        f.write(data)
    try:
        shutil.copymode(path,tmp)
        if path.read_bytes()!=expected:
            raise RuntimeError('서버 파일 동시 변경 감지')
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)
def verify(data):
    for _ in range(20):
        time.sleep(2)
        if signature(current())==signature(json.loads(data)) and path.read_bytes()==data:
            health()
            return
    raise RuntimeError('Grafana 반영 시간 초과')
replace(new,original)
try:
    verify(new)
except BaseException:
    replace(backup.read_bytes(),new)
    verify(original)
    print('기존 대시보드 복구 완료')
    raise
print('moduply-lab verified',digest(new))
PY
} | ssh -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=8 \
    -i "$key" "ubuntu@$host" "python3 -c 'import json,sys; line=sys.stdin.readline(); sys.exit(2) if not line else None; login=json.loads(line); exec(sys.stdin.read())' $mode"
