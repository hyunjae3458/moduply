#!/usr/bin/env bash
# Run locally only after reviewing and applying the personal Terraform plan.
set -euo pipefail
cd "$(dirname "$0")/../.."
tf() { terraform -chdir=infra/terraform output -raw "$1"; }
host=$(tf host)
db=$(tf db_host)
arn=$(tf secret_arn)
account=$(aws sts get-caller-identity --query Account --output text)
[[ "$arn" == arn:aws:secretsmanager:ap-northeast-2:"$account":secret:* ]]
[[ "$db" =~ ^moduply-lab-[a-z0-9.-]+\.ap-northeast-2\.rds\.amazonaws\.com$ ]]
remote=(ssh -o IdentitiesOnly=yes -i "${LAB_KEY:-$HOME/.ssh/moduply-lab}" "ubuntu@$host")
"${remote[@]}" 'cloud-init status --wait && mkdir -p ~/lab'
COPYFILE_DISABLE=1 tar -czf - --exclude=.DS_Store --exclude=".env*" --exclude="*.key" --exclude='*.pem' \
  Dockerfile .dockerignore gradlew gradle build.gradle settings.gradle src/main monitoring infra/lab |
  "${remote[@]}" 'tar -xzf - -C ~/lab'
"${remote[@]}" 'cd ~/lab/infra/lab && bash setup.sh'
aws secretsmanager get-secret-value --region ap-northeast-2 --secret-id "$arn" \
  --query SecretString --output text |
  "${remote[@]}" "cd ~/lab/infra/lab && python3 init_db.py $db"
"${remote[@]}" 'cd ~/lab/infra/lab && sudo docker compose up -d --wait --wait-timeout 240 && bash verify.sh'
