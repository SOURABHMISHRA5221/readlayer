#!/usr/bin/env bash
# Deploy the finals workspace to STAGING only. Production is never touched.
#
#   tools/finals/deploy_staging.sh              API + web preview channel
#   tools/finals/deploy_staging.sh --ext        also build the extension against staging
#   tools/finals/deploy_staging.sh --api-only   API only
#   tools/finals/deploy_staging.sh --warm       keep one warm instance (Demo Day only; costs money;
#                                               deliberately not auto-approved)
#
# Staging = Cloud Run readlayer-api-finals + Firestore database "finals" + Hosting channel "finals".
# The API image is built from the current commit and tagged with it, so every staging deploy is
# traceable to a commit on the local finals branch.
set -euo pipefail

PROJECT=readlayer-sourabh-26
REGION=asia-south1
SERVICE=readlayer-api-finals          # never readlayer-api
DATABASE=finals                       # never (default)
CHANNEL=finals
HOSTING_TARGET=app
SA="readlayer-api@$PROJECT.iam.gserviceaccount.com"
SECRETS="UID_HASH_SALT=uid-hash-salt:latest,TAVILY_API_KEY=tavily-api-key:latest,YOUTUBE_API_KEY=youtube-api-key:latest"
EXT_ORIGIN="chrome-extension://lnfamfbeffepopbmedfenfmgljoacbmg"
ENV_FILE=tools/finals/deploy.finals.env.yaml

WEB=1; EXT=0; WARM=0
for arg in "$@"; do
  case "$arg" in
    --ext) EXT=1 ;;
    --api-only) WEB=0 ;;
    --warm) WARM=1 ;;
    *) echo "unknown option $arg (use --ext, --api-only, --warm)" >&2; exit 1 ;;
  esac
done

root="$(git rev-parse --show-toplevel)"
cd "$root"
export CLOUDSDK_CONFIG="${CLOUDSDK_CONFIG:-$HOME/.config/gcloud-readlayer}"

die() { echo "staging deploy refused: $*" >&2; exit 1; }

# 1. Guards.
[ "$SERVICE" = "readlayer-api-finals" ] || die "service must be readlayer-api-finals"
git remote -v | grep -qi "github.com" && die "this checkout has a GitHub remote; run from the finals workspace"
[ -z "$(git status --porcelain)" ] || die "commit your changes first, so the image matches a commit"
grep -q "firestore_database" apps/api/app/config.py \
  || die "this code has no FIRESTORE_DATABASE setting yet, so it would write to production Firestore. Merge w0-staging first."
grep -q "^FIRESTORE_DATABASE: $DATABASE\$" "$ENV_FILE" || die "$ENV_FILE must set FIRESTORE_DATABASE: $DATABASE"

want_account="$(sed -En 's/^ACCOUNT *:?= *//p' .gcp.local.mk 2>/dev/null | head -1)"
actual="$(gcloud config list --format='value(core.account,core.project)' | tr '\t' ' ')"
[ -n "$want_account" ] || die ".gcp.local.mk has no ACCOUNT"
[ "$actual" = "$want_account $PROJECT" ] || die "gcloud identity mismatch: got '$actual', want '$want_account $PROJECT'"

gcloud firestore databases describe --database="$DATABASE" --project "$PROJECT" --format='value(name)' >/dev/null \
  || die "Firestore database '$DATABASE' doesn't exist yet (see README, step 4)"

sha="$(git rev-parse --short=12 HEAD)"
image="$REGION-docker.pkg.dev/$PROJECT/cloud-run-source-deploy/$SERVICE:$sha"
echo "staging deploy of commit $sha"

# The env file's CORS_ORIGINS names the production web origin, and every deploy below re-applies
# that file. A plain deploy then adds the preview origin (step 4); --api-only has no web step, so
# read the preview origin the running service allows now and re-apply it after the deploy.
# Without this, an --api-only deploy cuts the preview web app off from the API.
preview_origin() {
  gcloud run services describe "$SERVICE" --region "$REGION" --project "$PROJECT" \
    --format='value(spec.template.spec.containers[0].env)' 2>/dev/null \
    | grep -oE "https://$PROJECT--$CHANNEL-[a-z0-9]+\.web\.app" | head -1
}
kept_web=""
if [ "$WEB" = "0" ]; then
  kept_web="$(preview_origin)"
  [ -n "$kept_web" ] || die "--api-only: the running service allows no '$CHANNEL' preview origin to keep; run a plain deploy"
  echo "  keeping preview origin: $kept_web"
fi

# 2. Build the API image from this commit (production's image is not touched).
gcloud builds submit apps/api --tag "$image" --project "$PROJECT" --region "$REGION" --quiet

# 3. Deploy it as its own service.
min=0; [ "$WARM" = "1" ] && min=1
gcloud run deploy "$SERVICE" --image "$image" --region "$REGION" --project "$PROJECT" \
  --service-account "$SA" --allow-unauthenticated \
  --min-instances "$min" --max-instances 2 --cpu 1 --memory 1Gi --cpu-boost \
  --env-vars-file "$ENV_FILE" --set-secrets "$SECRETS" \
  --labels "stage=finals,commit=$sha" --quiet
api="$(gcloud run services describe "$SERVICE" --region "$REGION" --project "$PROJECT" --format='value(status.url)')"
curl -fsS "$api/health" >/dev/null && echo "  API healthy: $api"

# 4. Web app on a Hosting preview channel (production sites keep serving the submitted build).
web=""
if [ "$WEB" = "1" ]; then
  video="$(sed -En 's/^MEDIA_VIDEO_ENABLED: *"?(true|false)"? *$/\1/p' "$ENV_FILE")"
  VITE_API_BASE="$api" VITE_MEDIA_VIDEO="$video" VITE_DEMO_TEMPLATES=1 pnpm --filter web build
  out="$(pnpm exec firebase hosting:channel:deploy "$CHANNEL" --only "$HOSTING_TARGET" \
         --expires 30d --project "$PROJECT" --json)"
  web="$(printf '%s' "$out" | python3 -c '
import json, sys
text = sys.stdin.read()
data = json.loads(text[text.index("{"):])
for site in data.get("result", {}).values():
    if isinstance(site, dict) and site.get("url"):
        print(site["url"].rstrip("/")); break
')"
  [ -n "$web" ] || die "couldn't read the preview channel URL from firebase output"
  echo "  web preview: $web"

fi
cors_web="${web:-$kept_web}"
if [ -n "$cors_web" ]; then
  # Let the preview origin call the staging API. ^@^ switches gcloud's list separator so the
  # commas stay inside the one value.
  gcloud run services update "$SERVICE" --region "$REGION" --project "$PROJECT" --quiet \
    --update-env-vars "^@^CORS_ORIGINS=$cors_web,$EXT_ORIGIN"
fi

# 5. Optional: an extension build that talks to staging.
if [ "$EXT" = "1" ]; then
  VITE_API_BASE="$api" pnpm --filter extension build
  echo "  extension built against staging: apps/extension/dist"
  echo "  It has the same id as the production extension: disable that one before loading this unpacked."
fi

{
  echo "- $(date -u +%Y-%m-%dT%H:%MZ) staging deploy $sha: api $api${web:+, web $web}"
} >> tools/finals/reports/deploys.md

echo
echo "Staging is up."
echo "  API:  $api"
[ -n "$web" ] && echo "  Web:  $web"
echo "If Google sign-in fails on the preview URL, add its domain under Firebase console >"
echo "Authentication > Settings > Authorized domains (demo personas work without sign-in)."
