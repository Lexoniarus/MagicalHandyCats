import type { PyodideInterface } from "pyodide";
import type { CommandReply } from "../../bridge/contracts.ts";
import type { StartupPhase } from "../../bridge/StartupState.ts";
import type { WorkerRequest } from "./DurableCommandQueue.ts";
import { toBackendRequest } from "./WorkerRequest.ts";

interface Endpoint {
  dispatch_json(message: string): string;
  after_flush(): void;
}
export interface RuntimePorts {
  load(root: string): Promise<PyodideInterface>;
  fetch(url: URL): Promise<Response>;
}
const nativePorts: RuntimePorts = {
  async load(root) {
    const module = (await import(
      /* @vite-ignore */ new URL("runtime/pyodide.mjs", root).href
    )) as {
      loadPyodide(options: { indexURL: string }): Promise<PyodideInterface>;
    };
    return module.loadPyodide({ indexURL: new URL("runtime/", root).href });
  },
  fetch: (url) => fetch(url),
};

/** Own the mounted filesystem and Python session for one worker lifetime. */
export class PyodideRuntime {
  private python!: PyodideInterface;
  private endpoint: Endpoint | null = null;

  constructor(
    private readonly progress: (phase: StartupPhase) => void,
    private readonly ports: RuntimePorts = nativePorts,
  ) {}

  async dispatch(request: WorkerRequest): Promise<CommandReply> {
    if (request.name === "initialize") {
      await this.initialize(String(request.args.root));
      this.progress("flushing-save");
    }
    if (!this.endpoint)
      throw new Error("Die Katzen-Sitzung ist noch nicht bereit.");
    return JSON.parse(
      this.endpoint.dispatch_json(JSON.stringify(toBackendRequest(request))),
    ) as CommandReply;
  }
  flush(): Promise<void> {
    return this.sync(false);
  }
  afterFlush(): void {
    this.endpoint?.after_flush();
  }

  private sync(populate: boolean): Promise<void> {
    return new Promise((resolve, reject) =>
      this.python.FS.syncfs(populate, (error: Error | null) =>
        error ? reject(error) : resolve(),
      ),
    );
  }
  private async initialize(root: string): Promise<void> {
    this.progress("loading-runtime");
    this.python = await this.ports.load(root);
    this.python.FS.mkdirTree("/mhc-save");
    this.python.FS.mount(this.python.FS.filesystems.IDBFS, {}, "/mhc-save");
    this.progress("restoring-save");
    await this.sync(true);
    this.progress("loading-core");
    await this.loadCore(root);
    await this.loadWheels(root);
    this.progress("initializing-session");
    this.endpoint = this.python.runPython(
      "import sys; sys.path.insert(0, '/app'); from magical_handy_cats.browser.bootstrap import create_browser_session; create_browser_session('/mhc-save/state.sqlite3')",
    ) as Endpoint;
  }
  private async response(path: string, root: string): Promise<Response> {
    const response = await this.ports.fetch(new URL(path, root));
    if (!response.ok)
      throw new Error(`Ein Teil des Katzen-Pakets fehlt: ${path}`);
    return response;
  }
  private async loadCore(root: string): Promise<void> {
    const code = await this.response("python/cat.zip", root);
    this.python.FS.mkdirTree("/app");
    this.python.unpackArchive(await code.arrayBuffer(), "zip", {
      extractDir: "/app",
    });
  }
  private async loadWheels(root: string): Promise<void> {
    const wheels: unknown = await (
      await this.response("python/wheels.json", root)
    ).json();
    if (
      !Array.isArray(wheels) ||
      wheels.some(
        (wheel) =>
          typeof wheel !== "string" || !/^[a-zA-Z0-9_.-]+[.]whl$/.test(wheel),
      )
    )
      throw new Error("Unpassende Abhängigkeiten.");
    const site = this.python.runPython(
      "import site; site.getsitepackages()[0]",
    ) as string;
    for (const wheel of wheels as string[]) {
      const response = await this.response(`python/${wheel}`, root);
      this.python.unpackArchive(await response.arrayBuffer(), "zip", {
        extractDir: site,
      });
    }
  }
}
