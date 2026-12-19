#!/usr/bin/env bash
# Local helper. Never copy the EC2 .env or DB password to the client.
set -euo pipefail
cd "$(dirname "$0")/../.."
mode=${1:-help}
case "$mode" in
  help|-h|--help)
    echo 'Usage: ./infra/lab/inspect.sh ssh|ps|logs|errors|signup|db|counts'
    exit 0 ;;
  ssh|ps|logs|errors|signup|db|counts) ;;
  *) echo 'Unknown command. Use --help.' >&2; exit 2 ;;
esac
host=$(terraform -chdir=infra/terraform output -raw host)
key=${LAB_KEY:-$HOME/.ssh/moduply-lab}
[[ -r "$key" && "$host" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] || {
  echo 'Check the Terraform host output and SSH key.' >&2; exit 1
}
remote=(ssh -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes -o ConnectTimeout=8 -i "$key")
target="ubuntu@$host"
lab='cd ~/lab/infra/lab && '
case "$mode" in
  ssh) exec "${remote[@]}" -t "$target" "${lab}exec bash -l" ;;
  ps) exec "${remote[@]}" "$target" "${lab}sudo docker compose ps" ;;
  logs) exec "${remote[@]}" "$target" "${lab}sudo docker compose logs --no-color --timestamps --tail 100 -f app" ;;
  errors) "${remote[@]}" "$target" "${lab}sudo docker compose logs --no-color --timestamps --since 4h app" |
    awk '/WARN|ERROR/ {print; n++} END {if (!n) print "No WARN/ERROR matches in available logs"}'
  ;;
  signup)
    "${remote[@]}" "$target" "${lab}sudo docker compose logs --no-color --timestamps --since 24h app" |
    python3 -c '
import re, sys
count = 0
for line in sys.stdin:
    if not re.search(r"POST\s*\|\s*/api/users\s*\]", line):
        continue
    if not re.search(r"WARN|ERROR|Exception", line):
        continue
    t = re.search(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", line)
    fields = sorted(set(re.findall(r"\bfield\s+\W*(name|email|password)\b", line)))
    print(t.group()+"Z" if t else "-", "validation" if "MethodArgumentNotValidException" in line else "warning/error", ",".join(fields) or "field unknown")
    count += 1
if not count:
    print("No matching signup warnings in available logs")
' ;;
  db|counts)
    # Read only generated values. Never source the remote env file as shell code.
    connect=$(cat <<'REMOTE'
set -eu
cd ~/lab/infra/lab
test -r rds.pem
export PGHOST="$(sed -n 's/^DB_HOST=//p' .env)"
export PGPASSWORD="$(sed -n 's/^APP_PASSWORD=//p' .env)"
test -n "$PGHOST" && test -n "$PGPASSWORD" || exit 1
export PGUSER=labapp PGDATABASE=moduply PGCONNECT_TIMEOUT=8
export PGSSLMODE=verify-full PGSSLROOTCERT="$PWD/rds.pem"
export PGOPTIONS="-c default_transaction_read_only=on -c statement_timeout=15000 -c timezone=Asia/Seoul"
export PSQL_HISTORY=/dev/null
exec psql -X -w -v ON_ERROR_STOP=1 -P pager=off
REMOTE
)
    if [[ "$mode" == db ]]; then
      exec "${remote[@]}" -t "$target" "$connect"
    fi
    "${remote[@]}" "$target" "$connect" <<'SQL'
SHOW transaction_read_only;
SELECT 'users' AS relation, count(*) AS total FROM users
UNION ALL SELECT 'contents',count(*) FROM contents
UNION ALL SELECT 'reviews',count(*) FROM reviews
UNION ALL SELECT 'playlists',count(*) FROM playlists
UNION ALL SELECT 'playlist_contents',count(*) FROM playlist_contents
UNION ALL SELECT 'playlist_subscriptions',count(*) FROM playlist_subscriptions
UNION ALL SELECT 'follows',count(*) FROM follows
UNION ALL SELECT 'conversations',count(*) FROM conversations
UNION ALL SELECT 'direct_messages',count(*) FROM direct_messages;
SQL
    ;;
esac
