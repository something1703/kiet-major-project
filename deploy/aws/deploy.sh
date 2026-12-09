#!/bin/bash
# The KIET Projects portal on AWS (one EC2 instance, deploy/aws/cloudformation.yml), run from a Mac with Docker and the
# AWS CLI. Adapted from the InnoTech'26 deployment.
#
#   ./deploy.sh stack      create/update the AWS resources (CloudFormation stack)
#   ./deploy.sh build      build the API and web images for arm64 and push them to ECR (changes nothing that is live)
#   ./deploy.sh release    back up, upload the settings, pull the images, create the database on first run, migrate, start
#   ./deploy.sh all        build + release
#   ./deploy.sh status     URLs, health and running containers
#   ./deploy.sh logs       last API/web log lines
#   ./deploy.sh backup     a database dump to S3 now
#   ./deploy.sh run CMD    a command on the instance (in /opt/kpp), e.g. ./deploy.sh run "docker compose ps"
#   ./deploy.sh github     let GitHub Actions release main (deploy-aws.yml): the OIDC role stack and the repository's
#                          aws-production environment and its variables. No AWS keys or app secrets go to GitHub.
#
# Every push to main that passes CI is released by GitHub (.github/workflows/deploy-aws.yml). A release from this Mac
# still works; "release" refuses to put back an older build than the one running, so use "all" after pulling.
#
# Settings and secrets: deploy/aws/tejasvi.env, or the file in KPP_AWS_CONFIG (git-ignored). Stops on any account other than
# the AWS_ACCOUNT_ID in that file. Email is off (written to the log) until that file sets EMAIL_BACKEND=smtp with
# SMTP_HOST, SMTP_PORT (587 STARTTLS or 465 SSL), SMTP_USER, SMTP_PASSWORD and EMAIL_SENDER ("Name <address>").
# For Gmail or Google Workspace, SMTP_PASSWORD is an app password, not the account password.
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$DIR/../.." && pwd)"
CONFIG="${KPP_AWS_CONFIG:-$DIR/tejasvi.env}"
[ -f "$CONFIG" ] || { echo "Missing $CONFIG." >&2; exit 1; }
set -a
# shellcheck source=/dev/null
source "$CONFIG"
set +a
export AWS_PROFILE AWS_REGION="${AWS_REGION:-ap-south-1}" AWS_PAGER=""
STACK="${STACK_NAME:-kiet-projects}"

check_account() {
  local actual
  actual="$(aws sts get-caller-identity --query Account --output text)"
  if [ "$actual" != "$AWS_ACCOUNT_ID" ]; then
    echo "AWS credentials ($AWS_PROFILE) are account $actual, but production.env says $AWS_ACCOUNT_ID. Stopping." >&2
    exit 1
  fi
}

output() {
  aws cloudformation describe-stacks --stack-name "$STACK" --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text
}

# Runs a shell script on the instance through SSM and prints its output.
remote() {
  local instance command_id status
  instance="$(output InstanceId)"
  command_id="$(aws ssm send-command --instance-ids "$instance" --document-name AWS-RunShellScript \
    --parameters "$(jq -n --arg c "$1" '{commands: [$c], executionTimeout: ["1800"]}')" \
    --query Command.CommandId --output text)"
  while true; do
    sleep 3
    status="$(aws ssm get-command-invocation --command-id "$command_id" --instance-id "$instance" --query Status --output text 2>/dev/null || echo Pending)"
    case "$status" in Pending | InProgress | Delayed) continue ;; esac
    break
  done
  aws ssm get-command-invocation --command-id "$command_id" --instance-id "$instance" --query StandardOutputContent --output text
  if [ "$status" != "Success" ]; then
    aws ssm get-command-invocation --command-id "$command_id" --instance-id "$instance" --query StandardErrorContent --output text >&2
    echo "Remote command $status." >&2
    return 1
  fi
}

hosts() {
  local ip dashed
  ip="$(output PublicIp)"
  dashed="${ip//./-}"
  PORTAL_HOSTS="${PORTAL_HOSTS_EXTRA:+$PORTAL_HOSTS_EXTRA, }portal-$dashed.sslip.io"
  ADMIN_HOSTS="${ADMIN_HOSTS_EXTRA:+$ADMIN_HOSTS_EXTRA, }admin-$dashed.sslip.io"
  PUBLIC_URL="https://portal-$dashed.sslip.io"
}

cmd_stack() {
  check_account
  local ami
  if aws cloudformation describe-stacks --stack-name "$STACK" >/dev/null 2>&1; then
    # Keep the image the instance was made from: a new one would replace the instance and its disk.
    ami="$(aws ec2 describe-instances --instance-ids "$(output InstanceId)" --query 'Reservations[0].Instances[0].ImageId' --output text)"
    aws cloudformation deploy --stack-name "$STACK" --template-file "$DIR/cloudformation.yml" --capabilities CAPABILITY_IAM \
      --parameter-overrides "AmiId=$ami" --no-fail-on-empty-changeset
  else
    ami="$(aws ssm get-parameter --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-arm64 --query Parameter.Value --output text)"
    aws cloudformation deploy --stack-name "$STACK" --template-file "$DIR/cloudformation.yml" --capabilities CAPABILITY_IAM \
      --parameter-overrides "AmiId=$ami"
  fi
}

cmd_build() {
  check_account
  local repo registry version
  repo="$(output EcrRepository)"
  registry="${repo%%/*}"
  version="$(git -C "$ROOT" rev-parse --short HEAD)$(git -C "$ROOT" diff --quiet HEAD -- server web || echo "-local")-$(date +%Y%m%d%H%M)"
  aws ecr get-login-password | docker login --username AWS --password-stdin "$registry" >/dev/null
  docker build --platform linux/arm64 --build-arg "APP_VERSION=$version" -t "$repo:api-$version" "$ROOT/server"
  docker build --platform linux/arm64 -f "$ROOT/web/Dockerfile" --build-arg "NEXT_PUBLIC_GOOGLE_CLIENT_ID=$GOOGLE_CLIENT_ID" \
    -t "$repo:web-$version" "$ROOT"
  docker push "$repo:api-$version"
  docker push "$repo:web-$version"
  echo "$version" > "$DIR/.last-build-$STACK-$AWS_ACCOUNT_ID"
  echo "Built and pushed $version."
}

cmd_release() {
  check_account
  local repo bucket version tmp
  repo="$(output EcrRepository)"
  bucket="$(output OpsBucket)"
  version="${1:-$(cat "$DIR/.last-build-$STACK-$AWS_ACCOUNT_ID")}"
  hosts
  # GitHub may have released something newer since this Mac's last build: never go back to an older commit by accident.
  local live
  live="$(curl -fsS --max-time 10 "$PUBLIC_URL/api/health" 2>/dev/null | jq -r '.version // empty' || true)"
  if [ -n "$live" ] && [ "$live" != "$version" ] && [ -z "${1:-}" ]; then
    if git -C "$ROOT" merge-base --is-ancestor "${version%%-*}" "${live%%-*}" 2>/dev/null && [ "${version%%-*}" != "${live%%-*}" ]; then
      echo "The site runs $live, newer than this Mac's last build ($version). Pull, then ./deploy.sh all." >&2
      exit 1
    fi
  fi
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' RETURN
  umask 077
  # Real email only once the password is there; otherwise every email is written to the log.
  local email_backend="${EMAIL_BACKEND:-}"
  [ -n "$email_backend" ] || { [ -n "${SMTP_PASSWORD:-}" ] && email_backend=smtp || email_backend=log; }
  # The settings the containers read. Secrets go to the private, encrypted ops bucket and the instance only.
  cat > "$tmp/server.env" <<EOF
ENVIRONMENT=production
APP_VERSION=$version
SESSION_SECRET=$SESSION_SECRET
GOOGLE_CLIENT_IDS=$GOOGLE_CLIENT_ID
PUBLIC_URL=$PUBLIC_URL
EMAIL_BACKEND=$email_backend
EMAIL_SENDER=${EMAIL_SENDER:-KIET Projects <no-reply@kiet.edu>}
SMTP_HOST=${SMTP_HOST:-}
SMTP_PORT=${SMTP_PORT:-587}
SMTP_USER=${SMTP_USER:-}
SMTP_PASSWORD=${SMTP_PASSWORD:-}
EXTERNAL_SIGN_IN_EMAILS=$EXTERNAL_SIGN_IN_EMAILS
DEVELOPER_EMAILS=$DEVELOPER_EMAILS
CONSOLE_REQUIRES_CLOUDFLARE_ACCESS=false
WEB_CONCURRENCY=3
EOF
  cat > "$tmp/compose.env" <<EOF
API_IMAGE=$repo:api-$version
WEB_IMAGE=$repo:web-$version
DB_PASSWORD=$DB_PASSWORD
DB_OWNER_PASSWORD=$DB_OWNER_PASSWORD
DB_APP_PASSWORD=$DB_APP_PASSWORD
PORTAL_HOSTS=$PORTAL_HOSTS
ADMIN_HOSTS=$ADMIN_HOSTS
EOF
  aws s3 cp --quiet "$DIR/compose.yml" "s3://$bucket/release/compose.yml"
  aws s3 cp --quiet "$DIR/Caddyfile" "s3://$bucket/release/Caddyfile"
  aws s3 cp --quiet "$DIR/remote/update.sh" "s3://$bucket/release/update.sh"
  aws s3 cp --quiet "$DIR/remote/backup.sh" "s3://$bucket/release/backup.sh"
  aws s3 cp --quiet --sse AES256 "$tmp/server.env" "s3://$bucket/release/server.env"
  aws s3 cp --quiet --sse AES256 "$tmp/compose.env" "s3://$bucket/release/compose.env"
  remote "set -euo pipefail; aws s3 cp --quiet s3://$bucket/release/update.sh /opt/kpp/update.sh; bash /opt/kpp/update.sh"
  echo "Portal: https://${PORTAL_HOSTS##*, }   Admin: https://${ADMIN_HOSTS##*, }"
}

# The role GitHub Actions assumes (github-deploy.yml, a stack of its own) and the repository settings deploy-aws.yml reads.
cmd_github() {
  check_account
  command -v gh >/dev/null || { echo "Needs the GitHub CLI (gh), signed in as a repository admin." >&2; exit 1; }
  local repo_slug subject ecr instance bucket provider create role env_name="aws-production"
  repo_slug="$(gh repo view --json nameWithOwner -q .nameWithOwner)"
  # GitHub's subject for this repository: "repo:owner/name", or with immutable subjects "repo:owner@id/name@id".
  subject="$(gh api "repos/$repo_slug/actions/oidc/customization/sub" -q '.sub_claim_prefix // empty' 2>/dev/null || true)"
  subject="${subject:-repo:$repo_slug}"
  ecr="$(output EcrRepository)"
  instance="$(output InstanceId)"
  bucket="$(output OpsBucket)"
  hosts
  provider="$(aws iam list-open-id-connect-providers --query "OpenIDConnectProviderList[?ends_with(Arn, '/token.actions.githubusercontent.com')].Arn | [0]" --output text)"
  create=true
  if [ -n "$provider" ] && [ "$provider" != None ]; then
    # Made by an earlier run of this stack, or by something else in the account: reuse it.
    if [ "$(aws cloudformation describe-stack-resources --stack-name "$STACK-github" --logical-resource-id GitHubProvider \
      --query 'StackResources[0].PhysicalResourceId' --output text 2>/dev/null || true)" != "$provider" ]; then
      create=false
    fi
  fi
  aws cloudformation deploy --stack-name "$STACK-github" --template-file "$DIR/github-deploy.yml" --capabilities CAPABILITY_IAM \
    --no-fail-on-empty-changeset --parameter-overrides "Repository=$repo_slug" "SubjectPrefix=$subject" "Environment=$env_name" "InstanceId=$instance" \
    "EcrRepositoryName=${ecr#*/}" "OpsBucket=$bucket" "CreateProvider=$create" "ExistingProviderArn=${provider/None/}"
  role="$(aws cloudformation describe-stacks --stack-name "$STACK-github" --query "Stacks[0].Outputs[?OutputKey=='RoleArn'].OutputValue" --output text)"
  # Only main may use the environment, so only main can assume the role.
  jq -n '{deployment_branch_policy: {protected_branches: false, custom_branch_policies: true}}' |
    gh api -X PUT "repos/$repo_slug/environments/$env_name" --input - >/dev/null
  gh api "repos/$repo_slug/environments/$env_name/deployment-branch-policies" -q '.branch_policies[].name' | grep -qx main ||
    gh api -X POST "repos/$repo_slug/environments/$env_name/deployment-branch-policies" -f name=main -f type=branch >/dev/null
  gh variable set AWS_DEPLOY_ROLE_ARN --env "$env_name" --body "$role"
  gh variable set AWS_REGION --env "$env_name" --body "$AWS_REGION"
  gh variable set AWS_INSTANCE_ID --env "$env_name" --body "$instance"
  gh variable set AWS_ECR_REPOSITORY --env "$env_name" --body "$ecr"
  gh variable set AWS_OPS_BUCKET --env "$env_name" --body "$bucket"
  gh variable set AWS_PUBLIC_URL --env "$env_name" --body "$PUBLIC_URL"
  # The OAuth web client id is baked into the static site; it is public, not a secret.
  gh variable set AWS_GOOGLE_CLIENT_ID --env "$env_name" --body "$GOOGLE_CLIENT_ID"
  echo "GitHub Actions may now release main to $PUBLIC_URL (role $role, environment $env_name)."
}

cmd_status() {
  check_account
  hosts
  echo "Portal: https://${PORTAL_HOSTS##*, }   Admin: https://${ADMIN_HOSTS##*, }"
  curl -fsS --max-time 10 "$PUBLIC_URL/api/health" || echo "(health check did not answer)"
  echo
  remote "cd /opt/kpp && docker compose --env-file compose.env ps --format 'table {{.Service}}\t{{.Status}}'"
}

case "${1:-}" in
  stack) cmd_stack ;;
  build) cmd_build ;;
  release) shift; cmd_release "$@" ;;
  all) cmd_build; cmd_release ;;
  status) cmd_status ;;
  github) cmd_github ;;
  logs) check_account; remote "cd /opt/kpp && docker compose --env-file compose.env logs --tail 60 api worker web" ;;
  backup) check_account; remote "bash /opt/kpp/backup.sh" ;;
  run) check_account; shift; remote "cd /opt/kpp && $*" ;;
  *) sed -n '2,22p' "$0"; exit 1 ;;
esac
