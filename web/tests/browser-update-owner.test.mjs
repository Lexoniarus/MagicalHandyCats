import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { stripTypeScriptTypes } from "node:module";

const source = readFileSync(
  new URL("../src/platforms/browser/BrowserUpdates.ts", import.meta.url),
  "utf8",
);
const js = stripTypeScriptTypes(source, { mode: "transform" });
const { BrowserUpdates } = await import(
  `data:text/javascript;base64,${Buffer.from(js).toString("base64")}`
);
const a = { sourceCommit: "a".repeat(40), packageId: "a".repeat(64) };
const b = { sourceCommit: "b".repeat(40), packageId: "b".repeat(64) };

class LocalChannel {
  constructor() {
    this.port1 = { onmessage: null, close() {} };
    this.port2 = {
      postMessage: (value) =>
        queueMicrotask(() => this.port1.onmessage?.({ data: value })),
    };
  }
}

async function environment(run, options = {}) {
  const keys = ["navigator", "document", "fetch", "location", "MessageChannel"];
  const saved = new Map(
    keys.map((key) => [key, Object.getOwnPropertyDescriptor(globalThis, key)]),
  );
  const callbacks = new Map();
  let checks = 0;
  let registrations = 0;
  let reloads = 0;
  let releaseShared;
  const sharedGate = new Promise((resolve) => {
    releaseShared = resolve;
  });
  const worker = (value) => {
    const states = new Set();
    const result = {
      state: "activated",
      addEventListener(_type, callback) {
        states.add(callback);
      },
      removeEventListener(_type, callback) {
        states.delete(callback);
      },
      setState(state) {
        result.state = state;
        for (const callback of states) callback();
      },
      postMessage(request, ports) {
        assert.equal(request.type, "mhc-update-status");
        ports[0].postMessage({
          ok: true,
          protocol: "mhc-update/v1",
          identity: value,
        });
      },
    };
    return result;
  };
  const registration = {
    scope: "https://example.test/Cat/",
    active: worker(a),
    waiting: null,
    installing: null,
    addEventListener() {},
    async update() {
      checks++;
    },
  };
  if (options.fresh) {
    registration.installing = worker(a);
    registration.installing.state = "installing";
    registration.active = null;
  }
  const container = {
    controller: registration.active,
    addEventListener(type, callback) {
      if (!callbacks.has(type)) callbacks.set(type, new Set());
      callbacks.get(type).add(callback);
    },
    removeEventListener(type, callback) {
      callbacks.get(type)?.delete(callback);
    },
    async getRegistration() {
      return options.fresh ? undefined : registration;
    },
    async register() {
      registrations++;
      return registration;
    },
  };
  const values = {
    navigator: {
      serviceWorker: container,
      locks: {
        async request(_name, _options, callback) {
          if (options.blockShared && _options.mode === "shared")
            await sharedGate;
          return callback({});
        },
      },
    },
    document: {
      querySelector(selector) {
        return options.documentSource && selector.includes("mhc-build-source")
          ? { content: options.documentSource }
          : null;
      },
    },
    fetch: async () =>
      new Response(JSON.stringify({ sourceCommit: a.sourceCommit })),
    location: {
      reload() {
        reloads++;
      },
      replace() {
        reloads++;
      },
    },
    MessageChannel: LocalChannel,
  };
  for (const key of keys)
    Object.defineProperty(globalThis, key, {
      value: values[key],
      configurable: true,
    });
  try {
    await run({
      registration,
      container,
      worker,
      releaseShared,
      emitController() {
        for (const callback of callbacks.get("controllerchange") || [])
          callback();
      },
      get checks() {
        return checks;
      },
      get registrations() {
        return registrations;
      },
      get reloads() {
        return reloads;
      },
      receive: async (event) => {
        for (const callback of callbacks.get("message") || []) callback(event);
        await new Promise((resolve) => setImmediate(resolve));
      },
    });
  } finally {
    for (const key of keys) {
      const old = saved.get(key);
      if (old) Object.defineProperty(globalThis, key, old);
      else delete globalThis[key];
    }
  }
}

test("ordinary startup reuses its registration without an automatic update check", async () => {
  await environment(async (env) => {
    const owner = new BrowserUpdates(new URL("https://example.test/Cat/"));
    await owner.initialize();
    assert.deepEqual(owner.current.running, a);
    assert.equal(env.checks, 0);
    assert.equal(env.registrations, 0);
    await owner.check();
    assert.equal(env.checks, 1);
    assert.equal(owner.current.phase, "current");
  });
});

test("a complete waiting update is visible without silently stopping the current runtime", async () => {
  await environment(async (env) => {
    env.registration.waiting = env.worker(b);
    const owner = new BrowserUpdates(new URL("https://example.test/Cat/"));
    let shutdowns = 0;
    owner.attachShutdown(async () => {
      shutdowns++;
    });
    await owner.initialize();
    assert.deepEqual(owner.current.available, b);
    assert.equal(owner.current.phase, "ready");
    assert.equal(owner.current.canRestart, true);
    assert.equal(shutdowns, 0);
    assert.equal(env.reloads, 0);
    // Subscribers cannot mutate the update owner's identity.
    owner.current.running.sourceCommit = "changed";
    assert.deepEqual(owner.current.running, a);
  });
});

test("a starter behind a changed controller reloads before creating its Python writer", async () => {
  await environment(async (env) => {
    const owner = new BrowserUpdates(new URL("https://example.test/Cat/"));
    await owner.initialize();
    env.container.controller = env.worker(b);
    let starts = 0;
    const started = await owner.runRuntimeStart(async () => {
      starts++;
    });
    assert.equal(started, false);
    assert.equal(starts, 0);
    assert.equal(env.reloads, 1);
  });
});

test("prepare acknowledges only its probed target and a successful durable shutdown", async () => {
  await environment(async (env) => {
    env.registration.waiting = env.worker(b);
    const owner = new BrowserUpdates(new URL("https://example.test/Cat/"));
    owner.attachShutdown(async () => {
      throw new Error("The save is pending");
    });
    await owner.initialize();
    const replies = [];
    const port = {
      postMessage(value) {
        replies.push(value);
      },
    };
    const request = {
      protocol: "mhc-update/v1",
      token: "handoff-token-1234",
      targetPackageId: b.packageId,
    };
    await env.receive({
      data: { ...request, type: "mhc-update-probe" },
      ports: [port],
    });
    assert.equal(replies.at(-1).ok, true);
    await env.receive({
      data: { ...request, type: "mhc-update-prepare" },
      ports: [port],
    });
    assert.equal(replies.at(-1).ok, false);
    assert.match(replies.at(-1).error, /pending/);
    assert.equal(owner.current.phase, "blocked");
    assert.equal(env.reloads, 0);
  });
});

test("explicit downloads wait behind an exclusive update gate before checking the network", async () => {
  await environment(
    async (env) => {
      const owner = new BrowserUpdates(new URL("https://example.test/Cat/"));
      await owner.initialize();
      const checking = owner.check();
      await new Promise((resolve) => setImmediate(resolve));
      assert.equal(env.checks, 0);
      env.releaseShared();
      await checking;
      assert.equal(env.checks, 1);
    },
    { blockShared: true },
  );
});

test("first installation waits for every sealed file and the claimed controller before admitting startup", async () => {
  await environment(
    async (env) => {
      const owner = new BrowserUpdates(new URL("https://example.test/Cat/"));
      let ready = false;
      const initialized = owner.initialize().then((value) => {
        ready = value;
        return value;
      });
      await new Promise((resolve) => setImmediate(resolve));
      assert.equal(ready, false);
      assert.equal(owner.current.phase, "downloading");
      const installing = env.registration.installing;
      env.registration.installing = null;
      env.registration.active = installing;
      installing.setState("installed");
      await new Promise((resolve) => setImmediate(resolve));
      assert.equal(ready, false);
      env.container.controller = installing;
      installing.setState("activated");
      env.emitController();
      assert.equal(await initialized, true);
      assert.deepEqual(owner.current.running, a);
      assert.equal(env.checks, 0);
      assert.equal(env.registrations, 1);
    },
    { fresh: true },
  );
});

test("a changed first-install controller reloads the document before any Python fetch can start", async () => {
  await environment(
    async (env) => {
      const owner = new BrowserUpdates(new URL("https://example.test/Cat/"));
      const initialized = owner.initialize();
      await new Promise((resolve) => setImmediate(resolve));
      const installing = env.registration.installing;
      env.registration.installing = null;
      env.registration.active = env.worker(b);
      installing.setState("installed");
      env.container.controller = env.registration.active;
      env.emitController();
      assert.equal(await initialized, false);
      assert.equal(env.reloads, 1);
    },
    { fresh: true },
  );
});

test("the sealed document source cannot be replaced by metadata from an older controlling cache", async () => {
  await environment(
    async (env) => {
      const owner = new BrowserUpdates(new URL("https://example.test/Cat/"));
      assert.equal(await owner.initialize(), false);
      assert.equal(owner.current.running.sourceCommit, b.sourceCommit);
      assert.equal(owner.current.running.packageId, null);
      assert.equal(env.reloads, 1);
      assert.equal(env.checks, 0);
    },
    { documentSource: b.sourceCommit },
  );
});
