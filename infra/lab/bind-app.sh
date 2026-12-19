#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
ip=$(ip -4 route get 1.1.1.1 | awk '{for(i=1;i<=NF;i++) if($i=="src") print $(i+1)}')
[[ "$ip" =~ ^10\.42\.1\.[0-9]+$ ]]
if grep -q '^APP_PRIVATE_IP=' .env; then
  sed -i "s/^APP_PRIVATE_IP=.*/APP_PRIVATE_IP=$ip/" .env
else
  printf '\nAPP_PRIVATE_IP=%s\n' "$ip" >>.env
fi
