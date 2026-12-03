/** Seal one coherent application cache; updates wait for old clients to close. */
import { createHash } from "node:crypto";
import { readFile, readdir, writeFile } from "node:fs/promises";
import { resolve, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { build as compileWorker } from "vite";
const directory = resolve(process.argv[2] || "dist");
let build = {};
try {
  build = JSON.parse(await readFile(resolve(directory, "build.json"), "utf8"));
} catch {}
try {
  const upgradePath = resolve(directory, "upgrade.html");
  const html = await readFile(upgradePath, "utf8");
  await writeFile(
    upgradePath,
    html
      .replaceAll("__MHC_SOURCE_COMMIT__", build.sourceCommit || "unknown")
      .replace(
        /(<meta\b[^>]*name=["']mhc-upgrade["'][^>]*content=["'])[^"']*(["'])/g,
        `$1${build.sourceCommit || "unknown"}$2`,
      ),
  );
} catch (error) {
  if (error.code !== "ENOENT") throw error;
}
for (const filename of ["index.html", "upgrade.html"]) {
  try {
    const path = resolve(directory, filename);
    const html = await readFile(path, "utf8");
    const source = build.sourceCommit || "unknown";
    const marker =
      /(<meta\b[^>]*name=["']mhc-build-source["'][^>]*content=["'])[^"']*(["'])/g;
    await writeFile(
      path,
      html.includes('name="mhc-build-source"') ||
        html.includes("name='mhc-build-source'")
        ? html.replace(marker, `$1${source}$2`)
        : html.replace(
            "</head>",
            `<meta name="mhc-build-source" content="${source}"></head>`,
          ),
    );
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
  }
}
async function files(root) {
  const result = [];
  for (const entry of await readdir(root, { withFileTypes: true })) {
    const path = resolve(root, entry.name);
    if (entry.isDirectory()) result.push(...(await files(path)));
    else if (
      entry.isFile() &&
      !["sw.js", "package-manifest.json"].includes(entry.name)
    )
      result.push(path);
  }
  return result;
}
const records = {};
for (const path of (await files(directory)).sort()) {
  const data = await readFile(path);
  records[relative(directory, path).split(sep).join("/")] = {
    size: data.length,
    sha256: createHash("sha256").update(data).digest("hex"),
  };
}
const identity = createHash("sha256")
  .update(JSON.stringify(records))
  .digest("hex");
const complete =
  !!records["runtime/pyodide.asm.wasm"] &&
  !!records["python/cat.zip"] &&
  !!records["runtime-assets/manifest.json"];
await writeFile(
  resolve(directory, "package-manifest.json"),
  JSON.stringify(
    {
      product: "magical-handy-cats",
      format: 1,
      complete,
      id: identity,
      ...build,
      files: records,
    },
    null,
    2,
  ),
);
const compiled = await compileWorker({
  configFile: false,
  publicDir: false,
  logLevel: "warn",
  define: {
    __MHC_WORKER_CONFIG__: JSON.stringify({
      cacheName: `mhc-app-${identity}`,
      files: records,
      identity: {
        packageId: identity,
        sourceCommit: build.sourceCommit || null,
      },
    }),
  },
  build: {
    write: false,
    emptyOutDir: false,
    target: "es2022",
    minify: false,
    lib: {
      entry: fileURLToPath(
        new URL("../src/platforms/service-worker/entry.ts", import.meta.url),
      ),
      name: "MagicalHandyCatsWorker",
      formats: ["iife"],
    },
  },
});
const output = (Array.isArray(compiled) ? compiled : [compiled])
  .flatMap((bundle) => bundle.output)
  .filter((entry) => entry.type === "chunk");
if (output.length !== 1) throw new Error("Expected one compiled worker chunk");
await writeFile(resolve(directory, "sw.js"), output[0].code);
console.log(
  `Sealed ${Object.keys(records).length} files; complete runtime: ${complete}`,
);
