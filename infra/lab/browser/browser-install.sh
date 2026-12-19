#!/bin/bash
set -euo pipefail
cd ~/lab/infra/lab
private_ip=$(ip -4 route get 1.1.1.1 | awk '{for(i=1;i<=NF;i++) if($i=="src") print $(i+1)}')
[[ "$private_ip" =~ ^10\.42\.1\.[0-9]+$ ]]
sed "s/PRIVATE_IP/$private_ip/g" browser/browser.conf > browser/active.conf
chmod 644 browser/active.conf
opts=(--network host -v "$PWD/browser/active.conf:/etc/nginx/conf.d/default.conf:ro")
sudo docker run --rm "${opts[@]}" nginx:1.28-alpine nginx -t
umask 077
python3 - <<'PY'
import activity, secrets, pathlib, json
p=pathlib.Path("browser/accounts.json")
if not p.exists():
    with p.open("x") as f:
        json.dump({"bot"+n:"A1!"+secrets.token_hex(8) for n in ("gpt","gemini","claude","pickle","bird")},f)
for name,password in json.loads(p.read_text()).items():
    activity.login(name,password)
PY
if sudo docker inspect moduply-browser >/dev/null 2>&1; then
  [[ $(sudo docker inspect -f '{{ index .Config.Labels "moduply.lab" }}' moduply-browser) == browser ]]
  sudo docker restart moduply-browser
else
  sudo docker run -d --restart unless-stopped --label moduply.lab=browser --name moduply-browser "${opts[@]}" nginx:1.28-alpine
fi
base="http://$private_ip:18080"
curl --retry 5 --retry-connrefused -fsS "$base/sign-in" | grep -q 'id="root"'
[[ $(curl -s -o /dev/null -w '%{http_code}' "$base/actuator/prometheus") == 404 ]]
[[ $(curl -s -X POST -o /dev/null -w '%{http_code}' "$base/api/users") == 403 ]]
python3 browser/check-browser.py "$base"
