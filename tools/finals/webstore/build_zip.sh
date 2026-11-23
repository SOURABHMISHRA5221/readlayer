#!/usr/bin/env bash
# Chrome Web Store package for the Gloss extension (finals w1-reach).
#
#   tools/finals/webstore/build_zip.sh
#
# The same recipe as `make extension-zip` (build, then zip dist/), with one difference: the
# manifest in the zip has no `key` (apps/extension/scripts/store-manifest.mjs says why). The
# unpacked build in apps/extension/dist keeps its key and its pinned id.
#
# It builds against apps/extension/.env.production (public URLs only), needs no cloud access,
# uploads nothing and changes nothing outside this folder. Sourabh uploads the zip himself.
set -euo pipefail

root="$(git rev-parse --show-toplevel)"
cd "$root"

pnpm --filter extension build

stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT
cp -R apps/extension/dist/. "$stage/"
node apps/extension/scripts/store-manifest.mjs "$stage/manifest.json"

# Nothing a reviewer shouldn't find in a package: source maps, dotfiles, env files.
extra="$(cd "$stage" && find . \( -name '*.map' -o -name '.*' -o -name '*.env*' \) -not -name '.' | head -5)"
[ -z "$extra" ] || { echo "unexpected files in the package:"; echo "$extra"; exit 1; }

version="$(node -p "JSON.parse(require('fs').readFileSync('$stage/manifest.json','utf8')).version")"
out="tools/finals/webstore/gloss-webstore-$version.zip"
rm -f "$out"
(cd "$stage" && zip -qr -X "$root/$out" .)

echo "wrote $out"
echo "  size:   $(wc -c < "$out" | tr -d ' ') bytes"
echo "  sha256: $(shasum -a 256 "$out" | cut -d' ' -f1)"
echo "  files:"
unzip -Z1 "$out" | sed 's/^/    /'
