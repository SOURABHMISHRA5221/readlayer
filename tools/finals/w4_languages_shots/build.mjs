// Bundles the harness entries into OUT_DIR (argv[2]). The chooser's profile API and note cache are
// swapped for stubs so no auth, network or API is involved.
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, "../../..");
// esbuild is Vite's dependency in the web app (not hoisted to the repo root).
const fromWeb = createRequire(path.join(repo, "apps/web/package.json"));
const { build } = createRequire(fromWeb.resolve("vite"))("esbuild");
const out = process.argv[2];
const stubs = {
  profileApi: path.join(here, "stubs/profileApi.ts"),
  explanations: path.join(here, "stubs/explanations.ts"),
};
const stub = {
  name: "stub",
  setup(b) {
    b.onResolve({ filter: /\/lib\/(profileApi|explanations)$/ }, (args) => ({
      path: stubs[args.path.split("/").pop()],
    }));
  },
};
await build({
  entryPoints: { card: path.join(here, "card.ts"), chooser: path.join(here, "chooser.tsx") },
  bundle: true,
  format: "iife",
  outdir: out,
  jsx: "automatic",
  define: { "process.env.NODE_ENV": '"production"' },
  nodePaths: [path.join(repo, "apps/web/node_modules"), path.join(repo, "packages/annotator/node_modules")],
  plugins: [stub],
  logLevel: "warning",
});
