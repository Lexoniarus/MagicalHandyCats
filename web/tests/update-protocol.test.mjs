import test from "node:test";
import assert from "node:assert/strict";
import { installUpdateProtocol } from "../.test-build/src/platforms/service-worker/update-coordinator.js";

const target = "b".repeat(64);
const token = "12345678-1234-1234-1234-123456789abc";

class LocalChannel {
  constructor() {
    this.port1 = { onmessage: null, close() {} };
    this.port2 = {
      postMessage: (value) =>
        queueMicrotask(() => this.port1.onmessage?.({ data: value })),
    };
  }
}

function fixture(options = {}) {
  const handlers = new Map();
  const traffic = [];
  const locks = [];
  let skipped = 0;
  let claimed = 0;
  let reads = 0;
  let targetReads = 0;
  const cacheEntries = new Map();
  const cacheStorage = {
    async keys() {
      return [...cacheEntries.keys()];
    },
    async open(name) {
      if (!cacheEntries.has(name)) cacheEntries.set(name, new Map());
      const entries = cacheEntries.get(name);
      return {
        async match(url) {
          return entries.get(url)?.clone();
        },
        async put(url, response) {
          entries.set(url, response.clone());
        },
        async keys() {
          return [...entries.keys()].map((url) => ({ url }));
        },
      };
    },
    async delete(name) {
      return cacheEntries.delete(name);
    },
  };
  const makeClient = (
    id,
    role = "ready",
    url = `https://example.test/Cat/${id}`,
  ) => ({
    id,
    url,
    postMessage(request, ports) {
      traffic.push({ id, type: request.type });
      if (!ports?.length || role === "legacy") return;
      const ok = !(
        role === "save-error" && request.type === "mhc-update-prepare"
      );
      ports[0].postMessage({
        ...request,
        ok,
        running: {
          packageId: role === "old-package" ? "a".repeat(64) : target,
        },
        error: ok ? undefined : "Browser flush failed",
      });
    },
  });
  const clients = options.clients
    ? options.clients.map((client) => ({
        ...client,
        postMessage(request, ports) {
          traffic.push({ id: client.id, type: request.type });
          client.postMessage(request, ports);
        },
      }))
    : [makeClient("writer"), makeClient("error-page")];
  const self = {
    registration: {
      installing: options.installing ? {} : null,
      waiting: options.noWaiting
        ? null
        : {
            postMessage(_request, ports) {
              targetReads++;
              ports[0].postMessage({
                protocol: "mhc-update/v1",
                identity: {
                  packageId:
                    options.replaced ||
                    (options.replaceAfter && targetReads > options.replaceAfter)
                      ? "c".repeat(64)
                      : target,
                },
              });
            },
          },
    },
    clients: {
      async matchAll() {
        reads++;
        return options.newClient && reads > 1
          ? [...clients, makeClient("new-window")]
          : clients;
      },
      async claim() {
        claimed++;
      },
    },
    navigator: {
      locks: {
        async request(name, _options, callback) {
          locks.push(name);
          return callback(
            (name === "mhc:writer" && options.writerBusy) || options.scopeBusy
              ? null
              : { name },
          );
        },
      },
    },
    addEventListener(name, handler) {
      handlers.set(name, handler);
    },
    async skipWaiting() {
      skipped++;
      let activated;
      handlers.get("activate")({
        waitUntil(promise) {
          activated = promise;
        },
      });
      await activated;
    },
  };
  installUpdateProtocol({
    root: new URL("https://example.test/Cat/"),
    configuration: {
      cacheName: `mhc-app-${target}`,
      files: {},
      identity: { packageId: target, sourceCommit: "b".repeat(40) },
    },
    caches: cacheStorage,
    clients: self.clients,
    registration: self.registration,
    locks: self.navigator.locks,
    createChannel: () => new LocalChannel(),
    schedule: (callback) => setTimeout(callback, 8),
    cancel: clearTimeout,
    skipWaiting: () => self.skipWaiting(),
    onMessage: (listener) => self.addEventListener("message", listener),
    onActivate: (listener) => self.addEventListener("activate", listener),
  });
  return {
    makeClient,
    traffic,
    locks,
    cacheEntries,
    async addCache(id, { mixed = false, marked = true, previous } = {}) {
      const cache = await cacheStorage.open(`mhc-app-${id}`);
      await cache.put(
        "https://example.test/Cat/index.html",
        new Response("HTML"),
      );
      if (mixed)
        await cache.put(
          "https://example.test/Other/index.html",
          new Response("Other"),
        );
      if (marked)
        await cache.put(
          "https://example.test/Cat/__mhc_cache_owner__",
          new Response(
            JSON.stringify({
              product: "magical-handy-cats",
              scope: "https://example.test/Cat/",
              packageId: id,
              previousId: previous,
            }),
          ),
        );
    },
    get skipped() {
      return skipped;
    },
    get claimed() {
      return claimed;
    },
    async apply(overrides = {}) {
      let result;
      let completed;
      handlers.get("message")({
        data: {
          type: "mhc-update-apply",
          token,
          targetPackageId: target,
          ...overrides,
        },
        source: { url: "https://example.test/Cat/" },
        ports: [
          {
            postMessage(value) {
              result = value;
            },
          },
        ],
        waitUntil(promise) {
          completed = promise;
        },
      });
      await completed;
      return result;
    },
  };
}

test("all windows confirm shutdown before fenced activation; previous caches are retained", async () => {
  const f = fixture();
  const result = await f.apply();
  assert.equal(result.ok, true);
  assert.equal(f.skipped, 1);
  assert.equal(f.claimed, 1);
  assert.deepEqual(f.locks, ["mhc:update:/Cat/", "mhc:writer"]);
  assert.deepEqual(
    f.traffic.map((row) => row.type),
    [
      "mhc-update-probe",
      "mhc-update-probe",
      "mhc-update-prepare",
      "mhc-update-prepare",
      "mhc-update-activated",
      "mhc-update-activated",
    ],
  );
});

test("an unknown legacy window blocks before any runtime is asked to stop", async () => {
  const setup = fixture();
  const f = fixture({
    clients: [setup.makeClient("writer"), setup.makeClient("old", "legacy")],
  });
  const result = await f.apply();
  assert.equal(result.ok, false);
  assert.equal(f.skipped, 0);
  assert.equal(
    f.traffic.some((row) => row.type === "mhc-update-prepare"),
    false,
  );
});

test("a failed flush blocks activation and informs already stopped peer windows", async () => {
  const setup = fixture();
  const f = fixture({
    clients: [
      setup.makeClient("writer", "save-error"),
      setup.makeClient("reader"),
    ],
  });
  const result = await f.apply();
  assert.equal(result.ok, false);
  assert.match(result.error, /flush/);
  assert.equal(f.skipped, 0);
  assert.equal(
    f.traffic.filter((row) => row.type === "mhc-update-aborted").length,
    2,
  );
});

test("a newly arrived window or legacy writer cannot slip between shutdown and activation", async () => {
  for (const option of [
    { newClient: true },
    { writerBusy: true },
    { scopeBusy: true },
  ]) {
    const f = fixture(option);
    assert.equal((await f.apply()).ok, false);
    assert.equal(f.skipped, 0);
  }
});

test("stale target and malformed handoff tokens never begin quiescence", async () => {
  for (const override of [
    { targetPackageId: "a".repeat(64) },
    { token: "old" },
  ]) {
    const f = fixture();
    assert.equal((await f.apply(override)).ok, false);
    assert.equal(f.traffic.length, 0);
    assert.equal(f.skipped, 0);
  }
});

test("unrelated same-origin app windows are outside the handoff scope", async () => {
  const setup = fixture();
  const f = fixture({
    clients: [
      setup.makeClient("writer"),
      setup.makeClient("other", "legacy", "https://example.test/Aiko/"),
    ],
  });
  assert.equal((await f.apply()).ok, true);
  assert.equal(
    f.traffic.some((row) => row.id === "other"),
    false,
  );
});

test("an installing or superseded target cannot commit, even after every save ACK", async () => {
  for (const options of [
    { replaced: true },
    { installing: true },
    { replaceAfter: 1 },
  ]) {
    const f = fixture(options);
    assert.equal((await f.apply()).ok, false);
    assert.equal(f.skipped, 0);
  }
});

test("writer-free cleanup keeps current and previous; unknown and mixed-scope caches remain", async () => {
  const f = fixture({ noWaiting: true });
  await f.addCache("c".repeat(64));
  await f.addCache("a".repeat(64));
  await f.addCache(target, { previous: "a".repeat(64) });
  await f.addCache("d".repeat(64), { mixed: true });
  await f.addCache("e".repeat(64), { marked: false });
  const result = await f.apply({ type: "mhc-update-prune" });
  assert.equal(result.deleted, 1);
  assert.deepEqual(
    [...f.cacheEntries.keys()],
    [
      `mhc-app-${"a".repeat(64)}`,
      `mhc-app-${target}`,
      `mhc-app-${"d".repeat(64)}`,
      `mhc-app-${"e".repeat(64)}`,
    ],
  );
});

test("cleanup cannot delete while a writer, unknown old client, staged update, or new client exists", async () => {
  const setup = fixture();
  for (const options of [
    { writerBusy: true },
    { newClient: true },
    { clients: [setup.makeClient("old", "old-package")] },
    { noWaiting: false },
  ]) {
    const f = fixture({ noWaiting: true, ...options });
    await f.addCache("c".repeat(64));
    await f.addCache("a".repeat(64));
    await f.addCache(target, { previous: "a".repeat(64) });
    assert.equal((await f.apply({ type: "mhc-update-prune" })).skipped, true);
    assert.equal(f.cacheEntries.size, 3);
  }
});
