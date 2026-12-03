import assert from "node:assert/strict";
import test from "node:test";
import {
  installUpdateFixture,
  updateWorkerBootstrap,
} from "../.test-build/browser-tests/update-worker-fixture.js";

test("an opaque new tab stays untouched until navigation exposes service workers", () => {
  const names = ["window", "navigator"];
  const descriptors = names.map((name) =>
    Object.getOwnPropertyDescriptor(globalThis, name),
  );
  const view = { Worker: class NativeWorker {} };
  Object.defineProperty(globalThis, "window", {
    configurable: true,
    value: view,
  });
  Object.defineProperty(globalThis, "navigator", {
    configurable: true,
    value: {},
  });
  try {
    const original = { ...view };
    assert.doesNotThrow(() =>
      installUpdateFixture({ hold: true, bootstrap: updateWorkerBootstrap }),
    );
    assert.deepEqual(view, original);
  } finally {
    names.forEach((name, index) => {
      if (descriptors[index])
        Object.defineProperty(globalThis, name, descriptors[index]);
      else delete globalThis[name];
    });
  }
});

test("classic Pixi and unrelated module workers preserve their native URL/options without instrumentation", () => {
  const descriptors = Object.fromEntries(
    ["window", "navigator", "location"].map((name) => [
      name,
      Object.getOwnPropertyDescriptor(globalThis, name),
    ]),
  );
  class NativeWorker extends EventTarget {
    constructor(url, options) {
      super();
      this.url = url;
      this.options = options;
      this.listeners = [];
    }
    addEventListener(type, listener, options) {
      this.listeners.push(type);
      super.addEventListener(type, listener, options);
    }
    postMessage(data, options) {
      this.message = { data, options };
    }
  }
  const view = { Worker: NativeWorker };
  Object.defineProperty(globalThis, "window", {
    configurable: true,
    value: view,
  });
  Object.defineProperty(globalThis, "navigator", {
    configurable: true,
    value: {
      serviceWorker: {
        addEventListener() {},
        controller: { scriptURL: "http://127.0.0.1:4173/app/sw.js" },
      },
    },
  });
  Object.defineProperty(globalThis, "location", {
    configurable: true,
    value: { href: "http://127.0.0.1:4173/app/" },
  });
  try {
    installUpdateFixture({ hold: true, bootstrap: updateWorkerBootstrap });
    for (const options of [
      undefined,
      { type: "classic", name: "MagicalHandyCats" },
      { type: "module", name: "renderer" },
    ]) {
      const url = new URL(
        "blob:http://127.0.0.1:4173/original-renderer-worker",
      );
      const worker = new view.Worker(url, options);
      assert.strictEqual(worker.url, url);
      assert.strictEqual(worker.options, options);
      assert.deepEqual(worker.listeners, []);
      const request = { type: "image-bitmap-check" };
      const transfer = [];
      worker.postMessage(request, transfer);
      assert.strictEqual(worker.message.data, request);
      assert.strictEqual(worker.message.options, transfer);
    }
    assert.deepEqual(view.updateFixtureWorkers, []);
    const options = { type: "module", name: "MagicalHandyCats" };
    const python = new view.Worker("python.worker.js", options);
    assert.equal(String(python.url).startsWith("blob:"), true);
    assert.strictEqual(python.options, options);
    assert.deepEqual(python.listeners, ["message"]);
    assert.deepEqual(view.updateFixtureWorkers, [python]);
    URL.revokeObjectURL(python.url);
  } finally {
    for (const [name, descriptor] of Object.entries(descriptors)) {
      if (descriptor) Object.defineProperty(globalThis, name, descriptor);
      else delete globalThis[name];
    }
  }
});

test("the CI wrapper preserves initialize and transfer ports arriving during module import", async () => {
  const worker = new EventTarget();
  let handler = null;
  Object.defineProperty(worker, "onmessage", {
    set(next) {
      if (handler) worker.removeEventListener("message", handler);
      handler = next;
      if (handler) worker.addEventListener("message", handler);
    },
  });
  class Store {
    put(value) {
      return value;
    }
  }
  let releaseImport;
  const importing = new Promise((resolve) => {
    releaseImport = resolve;
  });
  const received = [];
  const installOriginal = async () => {
    await importing;
    worker.onmessage = (event) => received.push(event);
  };
  // Only substitute the import operation; exercise the same buffering code as
  // browser CI with a deliberately delayed original module's real handler.
  const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
  const bootstrap = new AsyncFunction(
    "self",
    "IDBObjectStore",
    "MessageEvent",
    "installOriginal",
    updateWorkerBootstrap.replace(
      "await import(__FIXTURE_WORKER_URL__)",
      "await installOriginal()",
    ),
  );
  const completion = bootstrap(worker, Store, MessageEvent, installOriginal);
  const request = {
    protocol: "cat-room/v1",
    requestId: "actual-request",
    name: "initialize",
  };
  const channel = new MessageChannel();
  const first = new MessageEvent("message", {
    data: request,
    ports: [channel.port1],
    origin: "http://127.0.0.1:4173",
  });
  worker.dispatchEvent(first);
  assert.equal(received.length, 0);
  releaseImport();
  await completion;
  assert.equal(received.length, 1);
  assert.strictEqual(received[0].data, request);
  assert.strictEqual(received[0].ports[0], channel.port1);
  assert.equal(received[0].origin, first.origin);
  const later = new MessageEvent("message", { data: { name: "tick" } });
  worker.dispatchEvent(later);
  assert.strictEqual(received[1], later);
  worker.dispatchEvent(
    new MessageEvent("message", {
      data: { type: "ci-update-flush-fault", fail: true },
    }),
  );
  assert.throws(() => new Store().put("save"), { name: "QuotaExceededError" });
  assert.equal(received.length, 2);
  worker.dispatchEvent(
    new MessageEvent("message", {
      data: { type: "ci-update-flush-fault", fail: false },
    }),
  );
  assert.equal(new Store().put("save"), "save");
  channel.port1.close();
  channel.port2.close();
});
