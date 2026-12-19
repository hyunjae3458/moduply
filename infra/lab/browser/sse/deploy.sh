#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
src=$PWD
name=$(python3 build.py)
node --input-type=module --check < "public/assets/$name"
node test.cjs
node integration.cjs
if [[ ${1:-} == --test-only ]]; then exit 0; fi
repo="$HOME/moduply/infra/lab/browser/sse"
files=(build.py store.js deploy.sh release.sh browser.conf browser.before bundle.sha256 test.cjs integration.cjs verify.py)
if [[ "$src" != "$repo" ]]; then
  mkdir -p "$repo"
  for f in "${files[@]}"; do
    if [[ -e "$repo/$f" ]]; then cmp "$f" "$repo/$f"; else cp "$f" "$repo/$f"; fi
  done
fi
host=$(terraform -chdir="$HOME/moduply/infra/terraform" output -raw host)
remote=(ssh -o IdentitiesOnly=yes -o ConnectTimeout=7 -o ServerAliveInterval=15 -i "$HOME/.ssh/moduply-lab" "ubuntu@$host")
target="lab/infra/lab/browser/releases/sse-$(date +%Y%m%d-%H%M%S)-$$"
COPYFILE_DISABLE=1 tar -czf - public/index.html "public/assets/$name" browser.before browser.conf verify.py release.sh |
   "${remote[@]}" "umask 022; mkdir -p '$target' && tar -xzf - -C '$target' && bash '$target/release.sh'" 2>&1 | tee "$src/result.log"
