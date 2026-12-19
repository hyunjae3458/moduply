#!/usr/bin/env bash
# Safe entry point: create a reviewable plan, never apply.
set -euo pipefail
cd "$(dirname "$0")/../.."
umask 077
bash infra/lab/check.sh
cd infra/terraform
terraform init -input=false
terraform validate
terraform test
: "${AWS_PROFILE:?Set the personal AWS profile}"
: "${LAB_ACCOUNT:?Set the expected personal account ID}"
[[ $(aws sts get-caller-identity --query Account --output text) == "$LAB_ACCOUNT" ]] || {
  echo 'AWS account mismatch' >&2
  exit 1
}
key=${LAB_KEY:-$HOME/.ssh/moduply-lab}
if [[ ! -e "$key" && ! -e "$key.pub" ]]; then
  mkdir -p "$(dirname "$key")"
  ssh-keygen -t ed25519 -f "$key" -C moduply-lab
fi
export TF_VAR_public_key="$(cat "$key.pub")"
if [[ -z ${TF_VAR_operator_cidr:-} ]]; then
  operator_ip=$(curl -4fsS --max-time 10 https://checkip.amazonaws.com)
  export TF_VAR_operator_cidr="${operator_ip}/32"
fi
export TF_VAR_account_id="$LAB_ACCOUNT"
case "${1:-plan}" in
  plan) terraform plan -input=false -out=lab.tfplan ;;
  destroy) terraform plan -input=false -destroy -out=remove.tfplan ;;
  *) exit 2 ;;
esac
