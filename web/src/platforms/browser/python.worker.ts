/// <reference lib="webworker" />
import type { PyodideInterface } from "pyodide";
import type { CommandReply } from "../../bridge/contracts";
import { DurableCommandQueue, type WorkerRequest } from "./DurableCommandQueue";
import { toBackendRequest } from "./WorkerRequest";
import type { StartupPhase, StartupProgress } from "../../bridge/StartupState";

interface Endpoint {
  dispatch_json(message: string): string;
  after_flush(): void;
}
let python: PyodideInterface;
let endpoint: Endpoint | null = null;
function sync(populate: boolean): Promise<void> {
  return new Promise((resolve, reject) =>
    python.FS.syncfs(populate, (error: Error | null) =>
      error ? reject(error) : resolve(),
    ),
  );
}
function progress(phase: StartupPhase): void {
  self.postMessage({
    protocol: "cat-startup/v1",
    phase,
  } satisfies StartupProgress);
}
async function initialize(root: string): Promise<void> {
  progress("loading-runtime");
  const module = (await import(
    /* @vite-ignore */ new URL("runtime/pyodide.mjs", root).href
  )) as {
    loadPyodide: (options: { indexURL: string }) => Promise<PyodideInterface>;
  };
  python = await module.loadPyodide({
    indexURL: new URL("runtime/", root).href,
  });
  python.FS.mkdirTree("/mhc-save");
  python.FS.mount(python.FS.filesystems.IDBFS, {}, "/mhc-save");
  progress("restoring-save");
  await sync(true);
  progress("loading-core");
  const code = await fetch(new URL("python/cat.zip", root));
  if (!code.ok) throw new Error("Das Katzen-Paket fehlt.");
  python.FS.mkdirTree("/app");
  python.unpackArchive(await code.arrayBuffer(), "zip", { extractDir: "/app" });
  const wheels = (await (
    await fetch(new URL("python/wheels.json", root))
  ).json()) as string[];
  const site = python.runPython(
    "import site; site.getsitepackages()[0]",
  ) as string;
  for (const wheel of wheels) {
    if (!/^[a-zA-Z0-9_.-]+\.whl$/.test(wheel))
      throw new Error("Unpassende Abhängigkeit.");
    const response = await fetch(new URL(`python/${wheel}`, root));
    if (!response.ok) throw new Error(`Eine Abhängigkeit fehlt: ${wheel}`);
    python.unpackArchive(await response.arrayBuffer(), "zip", {
      extractDir: site,
    });
  }
  progress("initializing-session");
  endpoint = python.runPython(
    "import sys; sys.path.insert(0, '/app'); from magical_handy_cats.browser.bootstrap import create_browser_session; create_browser_session('/mhc-save/state.sqlite3')",
  ) as Endpoint;
}
const commands = new DurableCommandQueue({
  dispatch: async (request) => {
    if (request.name === "initialize") {
      await initialize(String(request.args.root));
      progress("flushing-save");
    }
    if (!endpoint) throw new Error("Die Katzen-Sitzung ist noch nicht bereit.");
    return JSON.parse(
      endpoint.dispatch_json(JSON.stringify(toBackendRequest(request))),
    ) as CommandReply;
  },
  flush: () => sync(false),
  releaseNetwork: () => {
    endpoint?.after_flush();
  },
});
self.onmessage = (event: MessageEvent<WorkerRequest>) => {
  void commands.execute(event.data).then((reply) => self.postMessage(reply));
};
