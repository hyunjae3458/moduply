#!/usr/bin/env bash
set -euo pipefail
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io docker-compose-v2 postgresql-client python3-websockets curl
sudo systemctl enable --now docker
curl -fsS https://truststore.pki.rds.amazonaws.com/ap-northeast-2/ap-northeast-2-bundle.pem -o rds.pem
chmod 644 rds.pem
if [[ ! -e .env ]]; then
  umask 077
  {
    for key in APP_PASSWORD JWT_KEY ADMIN_PASSWORD GRAFANA_PASSWORD; do
      echo "$key=$(openssl rand -hex 32)"
    done
    echo "TEST_PASSWORD=A1!$(openssl rand -hex 8)"
  } > .env.tmp
  mv .env.tmp .env
fi
bash bind-app.sh
sudo env DB_HOST=build.invalid docker compose build app
