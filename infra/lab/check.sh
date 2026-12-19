#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
terraform -chdir=infra/terraform fmt -check
for file in infra/lab/*.sh; do bash -n "$file"; done
export TMDB_READ_ACCESS_TOKEN=test SPORTS_DB_API_KEY=test APP_PRIVATE_IP=10.42.1.10 DB_HOST=test.invalid APP_PASSWORD=test JWT_KEY=test ADMIN_PASSWORD=test GRAFANA_PASSWORD=test
docker compose --env-file /dev/null -f infra/lab/compose.yaml config --format json |
python3 -c '
import ast, json, pathlib, sys
for f in pathlib.Path("infra/lab").glob("*.py"):
    ast.parse(f.read_text())
s = json.load(sys.stdin)["services"]
assert set(s) == {"app","redis","prometheus","grafana","node"}
assert {(k,p["host_ip"],str(p["published"])) for k,v in s.items() for p in v.get("ports", [])} == {
    ("app","10.42.1.10","18080"), ("app","127.0.0.1","8080"), ("grafana","127.0.0.1","3000"), ("prometheus","127.0.0.1","9090")}
app = s["app"]["environment"]
assert app["MODUPLY_EVENT_TYPE"] == "spring" and app["BINARY_CONTENT_STORAGE_TYPE"] == "local"
assert app["CONTENT_IMPORT_BATCH_ENABLED"] == app["CONTENT_IMPORT_BATCH_INITIAL_IMPORT_ENABLED"] == "true"
assert app["SPORTS_DB_API_KEY"] == app["TMDB_READ_ACCESS_TOKEN"] == "test"
assert "TMDB_BASE_URL" not in app and "SPORTS_DB_BASE_URL" not in app
assert "sslmode=verify-full" in app["RDS_URL"]
dashboard = json.loads(pathlib.Path("monitoring/dashboards/lab.json").read_text())
assert len(dashboard["panels"]) == 10
print("Static checks passed")
'
