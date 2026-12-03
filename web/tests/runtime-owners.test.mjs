import assert from "node:assert/strict";
import test from "node:test";
import { CommandJournal } from "../.test-build/src/bridge/CommandJournal.js";
import { PyodideRuntime } from "../.test-build/src/platforms/browser/PyodideRuntime.js";
import { WorkerTransport } from "../.test-build/src/bridge/WorkerTransport.js";

function journal(seed = {}) {
  const values = new Map(Object.entries(seed));
  const storage = {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
    removeItem: (key) => values.delete(key),
  };
  return {
    values,
    storage,
    owner: new CommandJournal(
      () => storage,
      () => "stable-install",
    ),
  };
}
test("journal persists identity before an effect and restores without replay", () => {
  const game = journal();
  game.owner.restore();
  game.owner.retain("care", "request-one");
  const second = new CommandJournal(
    () => game.storage,
    () => "unused",
  );
  second.restore();
  assert.equal(second.installationId, "stable-install");
  assert.deepEqual(second.pending, {
    requestId: "request-one",
    installationId: "stable-install",
  });
  second.pending.requestId = "external-mutation";
  assert.equal(second.pending.requestId, "request-one");
  second.retain("snapshot", "read-only");
  assert.equal(second.pending.requestId, "request-one");
  second.clear();
  assert.equal(second.pending, null);
});
test("malformed journals block admission and retain original bytes", () => {
  for (const raw of ["{broken", "[]", '{"requestId":1}', '"request"']) {
    const game = journal({ "mhc:pending": raw });
    assert.throws(() => game.owner.restore(), /Vorgang/);
    assert.equal(game.values.get("mhc:pending"), raw);
    assert.equal(game.owner.requiresRecovery, true);
    game.owner.clear();
    assert.equal(game.owner.requiresRecovery, false);
    assert.equal(game.values.has("mhc:pending"), false);
  }
});
test("failed journal write cannot admit an unrecorded mutation", () => {
  const game = journal();
  game.owner.restore();
  game.storage.setItem = () => {
    throw new Error("quota");
  };
  assert.throws(() => game.owner.retain("care", "request"), /quota/);
  assert.equal(game.owner.pending, null);
});
function runtime(options = {}) {
  const events = [],
    phases = [];
  let flushError = null;
  const endpoint = {
    dispatch_json(raw) {
      events.push(["dispatch", JSON.parse(raw)]);
      return JSON.stringify({ ok: true });
    },
    after_flush() {
      events.push(["after-flush"]);
    },
  };
  const python = {
    FS: {
      filesystems: { IDBFS: {} },
      mkdirTree: (path) => events.push(["mkdir", path]),
      mount: (...args) => events.push(["mount", ...args]),
      syncfs: (populate, callback) => {
        events.push(["sync", populate]);
        callback(flushError);
      },
    },
    unpackArchive: (_data, _format, config) =>
      events.push(["unpack", config.extractDir]),
    runPython: (source) =>
      source.startsWith("import site") ? "/site" : endpoint,
  };
  const ports = {
    load: async () => {
      if (options.loadError) throw options.loadError;
      return python;
    },
    fetch: async (url) => {
      events.push(["fetch", url.pathname]);
      if (url.pathname.endsWith("wheels.json"))
        return Response.json(options.wheels ?? ["sample.whl"]);
      return new Response("archive", { status: options.status ?? 200 });
    },
  };
  return {
    events,
    phases,
    owner: new PyodideRuntime((phase) => phases.push(phase), ports),
    failFlush: () => {
      flushError = new Error("flush failed");
    },
  };
}
const initialize = {
  name: "initialize",
  args: { root: "https://example.invalid/MagicalHandyCats/" },
  requestId: "init",
};
test("runtime mounts and restores before core/session creation and separates browser flush", async () => {
  const game = runtime();
  await game.owner.dispatch(initialize);
  assert.deepEqual(game.phases, [
    "loading-runtime",
    "restoring-save",
    "loading-core",
    "initializing-session",
    "flushing-save",
  ]);
  const restore = game.events.findIndex((row) => row[0] === "sync");
  const fetch = game.events.findIndex((row) => row[0] === "fetch");
  assert.ok(restore < fetch);
  const projected = game.events.find((row) => row[0] === "dispatch")[1];
  assert.equal(projected.name, "snapshot");
  assert.deepEqual(projected.args, {});
  assert.ok(!game.events.some((row) => row[0] === "after-flush"));
  await game.owner.flush();
  game.owner.afterFlush();
  assert.deepEqual(game.events.slice(-2), [["sync", false], ["after-flush"]]);
  game.failFlush();
  await assert.rejects(game.owner.flush(), /flush failed/);
});
test("runtime reports precise failed stage and never constructs endpoint after dependency errors", async () => {
  for (const options of [
    { loadError: new Error("wasm unavailable") },
    { status: 404 },
    { wheels: ["../escape.whl"] },
    { wheels: {} },
  ]) {
    const game = runtime(options);
    await assert.rejects(game.owner.dispatch(initialize));
    assert.ok(!game.events.some((row) => row[0] === "dispatch"));
    assert.ok(!game.phases.includes("flushing-save"));
  }
});
test("runtime refuses commands before initialization", async () => {
  await assert.rejects(
    runtime().owner.dispatch({ name: "care", args: {} }),
    /noch nicht bereit/,
  );
});

test("closed transport rejects pending work and fences late native messages", async () => {
  let receive,
    closed = 0,
    unsubscribed = 0;
  const replies = [];
  const transport = new WorkerTransport(
    {
      send() {},
      subscribe(listener) {
        receive = listener;
        return () => {
          unsubscribed++;
        };
      },
      close() {
        closed++;
      },
    },
    { reply: (reply) => replies.push(reply), progress() {}, failed() {} },
  );
  const pending = transport.request({ requestId: "one" });
  transport.close();
  transport.close();
  await assert.rejects(pending);
  receive({ protocol: "cat-room/v1", requestId: "one", ok: true });
  assert.deepEqual(replies, []);
  assert.equal(closed, 1);
  assert.equal(unsubscribed, 1);
});

test("timed-out transport accepts one correlated late result without replay or unsolicited state", async () => {
  let receive;
  const replies = [],
    requests = [],
    failures = [];
  const transport = new WorkerTransport(
    {
      send(request) {
        requests.push(request);
      },
      subscribe(listener) {
        receive = listener;
        return () => {};
      },
      close() {},
    },
    {
      reply: (reply) => replies.push(reply),
      progress() {},
      failed: (error) => failures.push(error),
    },
  );
  const pending = transport.request({ requestId: "known" }, 5);
  await assert.rejects(pending, /antwortet nicht/);
  assert.equal(failures.length, 1);
  receive({ protocol: "cat-room/v1", requestId: "unknown", ok: true });
  assert.equal(replies.length, 0);
  receive({
    protocol: "cat-room/v1",
    requestId: "known",
    ok: true,
    saved: true,
  });
  receive({
    protocol: "cat-room/v1",
    requestId: "known",
    ok: true,
    saved: true,
  });
  assert.equal(replies.length, 1);
  assert.equal(requests.length, 1);
  transport.close();
});
