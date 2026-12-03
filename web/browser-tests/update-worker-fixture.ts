/** Preserve native startup delivery while adding CI-only IDB fault injection. */
export const updateWorkerBootstrap = `
  let failUpdateFlush = false;
  let imported = false;
  const waiting = [];
  const originalPut = IDBObjectStore.prototype.put;
  IDBObjectStore.prototype.put = function(...args) {
    if (failUpdateFlush)
      throw new DOMException('CI injected IDB flush failure', 'QuotaExceededError');
    return originalPut.apply(this, args);
  };
  self.addEventListener('message', event => {
    if (event.data?.type === 'ci-update-flush-fault') {
      event.stopImmediatePropagation();
      failUpdateFlush = event.data.fail;
      return;
    }
    if (!imported) {
      event.stopImmediatePropagation();
      waiting.push(event);
    }
  });
  await import(__FIXTURE_WORKER_URL__);
  imported = true;
  for (const event of waiting.splice(0)) {
    self.dispatchEvent(new MessageEvent('message', {
      data: event.data,
      ports: event.ports,
      origin: event.origin,
      lastEventId: event.lastEventId,
    }));
  }
`;

/** Install only around the named Python module; renderer workers stay native. */
export function installUpdateFixture(options: {
  hold: boolean;
  bootstrap: string;
}): void {
  // Init scripts also run in the opaque about:blank of a newly opened tab.
  if (!navigator.serviceWorker) return;
  const bootstrap = options.bootstrap;
  const state = window as typeof window & {
    updateFixtureFault: string;
    updateFixtureRelease: (() => void)[];
    updateFixtureWorkers: Worker[];
    updateFixtureHoldInitialize: boolean;
    updateFixtureInitializeRelease: (() => void)[];
    updateFixtureWorkerControllers: string[];
  };
  state.updateFixtureFault = "none";
  state.updateFixtureRelease = [];
  state.updateFixtureWorkers = [];
  state.updateFixtureHoldInitialize = options.hold;
  state.updateFixtureInitializeRelease = [];
  state.updateFixtureWorkerControllers = [];
  navigator.serviceWorker.addEventListener("message", (event) => {
    const data = event.data;
    if (!data?.type?.startsWith("mhc-update-")) return;
    console.debug("update-fixture-event", data.type, data.token ?? "");
    const port = event.ports[0];
    if (data.type === "mhc-update-probe" && port) {
      if (state.updateFixtureFault === "lost-probe") {
        event.stopImmediatePropagation();
      } else if (state.updateFixtureFault === "stale-probe") {
        event.stopImmediatePropagation();
        port.postMessage({
          ok: true,
          protocol: "mhc-update/v1",
          token: "stale-operation-token",
          targetPackageId: data.targetPackageId,
        });
      }
    }
    if (
      data.type === "mhc-update-prepare" &&
      port &&
      state.updateFixtureFault === "hold-prepare"
    ) {
      const send = port.postMessage.bind(port);
      port.postMessage = (reply: unknown) => {
        state.updateFixtureRelease.push(() => send(reply));
      };
    }
  });
  const NativeWorker = window.Worker;
  window.Worker = class extends NativeWorker {
    private initializeId: string | null = null;

    constructor(url: string | URL, options?: WorkerOptions) {
      if (options?.type !== "module" || options.name !== "MagicalHandyCats") {
        super(url, options);
        return;
      }
      const original = new URL(url, location.href).href;
      const controller = navigator.serviceWorker.controller?.scriptURL ?? "";
      const source = bootstrap.replace(
        "__FIXTURE_WORKER_URL__",
        JSON.stringify(original),
      );
      super(
        URL.createObjectURL(new Blob([source], { type: "text/javascript" })),
        options,
      );
      this.addEventListener("message", (event: MessageEvent) => {
        const reply = event.data;
        if (
          state.updateFixtureHoldInitialize &&
          reply?.protocol === "cat-room/v1" &&
          reply.requestId === this.initializeId &&
          reply.ok &&
          reply.saved &&
          reply.snapshot?.durability.phase === "ready"
        ) {
          // Hold the real post-flush reply; no snapshot or endpoint is fabricated.
          event.stopImmediatePropagation();
          state.updateFixtureInitializeRelease.push(() => {
            this.dispatchEvent(new MessageEvent("message", { data: reply }));
          });
        }
      });
      state.updateFixtureWorkers.push(this);
      state.updateFixtureWorkerControllers.push(controller);
    }

    override postMessage(
      message: unknown,
      transferOrOptions: Transferable[] | StructuredSerializeOptions = [],
    ): void {
      if (
        message &&
        typeof message === "object" &&
        "name" in message &&
        message.name === "initialize" &&
        "requestId" in message
      )
        this.initializeId = String(message.requestId);
      if (Array.isArray(transferOrOptions))
        super.postMessage(message, transferOrOptions);
      else super.postMessage(message, transferOrOptions);
    }
  };
}
