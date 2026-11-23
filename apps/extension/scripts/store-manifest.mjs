// Chrome Web Store variant of the built manifest (finals w1-reach). The only change is dropping
// `key`: it pins the id of an unpacked build (the one judges load), and the Web Store assigns its
// own id to an uploaded item and refuses a package that carries a key. Everything else, the
// permissions above all, must be exactly what the unpacked build ships.
//
//   node scripts/store-manifest.mjs <path to a copy of dist/manifest.json>   (rewrites it in place)
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

export const STORE_PERMISSIONS = ["activeTab", "scripting", "storage"];
const SUMMARY_MAX = 132; // the store's limit for the manifest description
const FORBIDDEN = ["host_permissions", "optional_host_permissions", "optional_permissions", "content_scripts"];

/** The manifest to upload: the built one without `key`. Returns a new object. */
export function storeManifest(manifest) {
  const { key: _key, ...rest } = manifest;
  return rest;
}

/** Why the store would reject (or a reviewer would question) this manifest; empty when fine. */
export function storeProblems(manifest) {
  const problems = [];
  if ("key" in manifest) problems.push("key present");
  if (manifest.manifest_version !== 3) problems.push("manifest_version must be 3");
  if (!/^\d+(\.\d+){0,3}$/.test(manifest.version ?? "")) problems.push(`version ${manifest.version}`);
  if (!manifest.name) problems.push("name missing");
  const summary = manifest.description ?? "";
  if (!summary || summary.length > SUMMARY_MAX) problems.push(`description is ${summary.length} characters (1 to ${SUMMARY_MAX})`);
  const permissions = [...(manifest.permissions ?? [])].sort();
  if (JSON.stringify(permissions) !== JSON.stringify(STORE_PERMISSIONS)) problems.push(`permissions ${permissions}`);
  for (const field of FORBIDDEN) if (field in manifest) problems.push(`${field} present`);
  if (JSON.stringify(manifest).includes("<all_urls>")) problems.push("<all_urls> present");
  if (!manifest.icons?.["128"]) problems.push("128px icon missing");
  if (!manifest.externally_connectable?.matches?.length) problems.push("externally_connectable is empty");
  return problems;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const path = process.argv[2];
  if (!path) {
    console.error("usage: store-manifest.mjs <manifest.json>");
    process.exit(2);
  }
  const out = storeManifest(JSON.parse(readFileSync(path, "utf8")));
  const problems = storeProblems(out);
  if (problems.length) {
    console.error(`store manifest check failed: ${problems.join("; ")}`);
    process.exit(1);
  }
  writeFileSync(path, `${JSON.stringify(out, null, 2)}\n`);
  console.info(`store manifest: ${out.name} ${out.version}, no key, permissions ${out.permissions.join(", ")}`);
}
