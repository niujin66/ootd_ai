import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(__dirname, "..");
const entryFiles = [path.join(webRoot, "tests", "sizeChartEditor.test.ts")];
const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "ootd-web-tests-"));

let exitCode = 1;
try {
  const outFiles = [];
  for (const entry of entryFiles) {
    const base = path.basename(entry, path.extname(entry));
    const outfile = path.join(tmpDir, `${base}.mjs`);
    await build({
      entryPoints: [entry],
      outfile,
      bundle: true,
      platform: "node",
      format: "esm",
      target: "node20",
      sourcemap: "inline",
      logLevel: "warning",
    });
    outFiles.push(outfile);
  }
  const res = spawnSync(process.execPath, ["--test", ...outFiles], {
    stdio: "inherit",
    cwd: webRoot,
  });
  exitCode = res.status ?? 1;
} finally {
  fs.rmSync(tmpDir, { recursive: true, force: true });
}

process.exit(exitCode);
