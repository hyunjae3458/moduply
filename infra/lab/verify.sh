#!/usr/bin/env bash
set -euo pipefail
[[ $(curl -sS -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/actuator/prometheus) =~ ^(401|403|404)$ ]]
curl -fsS --retry 6 --retry-connrefused http://127.0.0.1:3000/api/health >/dev/null
curl -fsS http://127.0.0.1:8080/ready
curl -fsS http://127.0.0.1:8080/api/auth/csrf-token >/dev/null
for attempt in {1..12}; do
  if python3 - <<'PY'
import json
from urllib.parse import urlencode
from urllib.request import urlopen
for query in ['up{job="moduply"}', 'up{job="host"}', 'hikaricp_connections_active',
              'hikaricp_connections_acquire_seconds_bucket', 'hikaricp_connections_usage_seconds_bucket',
              'jvm_memory_used_bytes', 'node_memory_MemAvailable_bytes']:
    with urlopen("http://127.0.0.1:9090/api/v1/query?" + urlencode({"query":query}), timeout=5) as r:
        rows = json.load(r)["data"]["result"]
    if not rows or (query.startswith("up{") and rows[0]["value"][1] != "1"):
        print("Waiting for", query)
        raise SystemExit(1)
PY
  then
    echo "Metrics checks passed"
    exit 0
  fi
  sleep 5
done
exit 1
