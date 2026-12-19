#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
here=$PWD
lab=$HOME/lab/infra/lab
live=moduply-browser
testname=moduply-sse-test-$$
backup=moduply-browser-backup-$(date +%s)
exec 9>"$lab/browser/.release-lock"
flock -n 9 || exit 1
[[ $(sudo docker inspect -f '{{ index .Config.Labels "moduply.lab" }}' "$live") == browser ]]
ip=$(ip -4 route get 1.1.1.1 | awk '{for(i=1;i<=NF;i++) if($i=="src") print $(i+1)}')
[[ "$ip" =~ ^10\.42\.1\.[0-9]+$ ]]
sed "s/PRIVATE_IP/$ip/g" browser.before > before.conf
sed "s/PRIVATE_IP/$ip/g" browser.conf > active.conf
sed 's/PRIVATE_IP:18080/127.0.0.1:18081/g' browser.conf > test.conf
sudo docker exec "$live" cat /etc/nginx/conf.d/default.conf > actual.conf
if ! cmp -s actual.conf before.conf && ! cmp -s actual.conf active.conf; then
    echo 'Unexpected existing nginx config, stopped'; exit 1
fi
chmod 755 public public/assets
chmod 644 active.conf test.conf public/index.html public/assets/*.js
opts=(--network host --log-driver local --log-opt max-size=10m --log-opt max-file=3 -v "$here/public:/srv/moduply:ro")
image=$(sudo docker inspect -f '{{.Image}}' "$live")
conf=/etc/nginx/conf.d/default.conf
sudo docker run --rm "${opts[@]}" -v "$here/active.conf:$conf:ro" "$image" nginx -t
changed=no
finish(){
    code=$?
    trap - EXIT
    set +e
    sudo docker rm -f "$testname" >/dev/null 2>&1
    if [[ $changed == yes ]]; then
        echo "Restoring previous Nginx"
        if sudo docker inspect "$backup" >/dev/null 2>&1; then
            if [[ $(sudo docker inspect -f '{{ index .Config.Labels "moduply.release" }}' "$live" 2>/dev/null) == "$backup" ]]; then
                sudo docker rm -f "$live"
            fi
            sudo docker rename "$backup" "$live"
        fi
        sudo docker update --restart unless-stopped "$live"
        sudo docker start "$live"
    fi
    exit "$code"
}
trap finish EXIT
trap 'exit 1' INT TERM HUP
sudo docker run -d --name "$testname" "${opts[@]}" -v "$here/test.conf:$conf:ro" "$image"
python3 verify.py http://127.0.0.1:18081
sudo docker rm -f "$testname" >/dev/null
changed=yes
sudo docker stop -t 5 "$live"
sudo docker rename "$live" "$backup"
sudo docker update --restart no "$backup"
sudo docker run -d --name "$live" --label moduply.lab=browser --label "moduply.release=$backup" --restart unless-stopped "${opts[@]}" -v "$here/active.conf:$conf:ro" "$image"
python3 verify.py https://agents.moduply.co.kr
sudo docker logs --since 2m "$live" 2>&1 | awk '$1=="LABERR" && $5=="/api/sse" {s[$2]++} END{for(k in s)print "SSE",k,s[k];if(s[404] || s[500] || s[502] || s[503] || s[504])exit 1}'
changed=no
echo "Verified. Previous container: $backup"
