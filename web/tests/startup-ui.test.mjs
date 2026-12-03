import assert from "node:assert/strict";
import test from "node:test";
import { StartupCoordinator } from "../.test-build/src/startup/StartupCoordinator.js";

const turn = () => new Promise((resolve) => setImmediate(resolve));
function deferred() {
  let resolve, reject;
  const promise = new Promise((ok, fail) => {
    resolve = ok;
    reject = fail;
  });
  return { promise, resolve, reject };
}
function boot({ migration = false, initialSetup = false } = {}) {
  const runtime = deferred(),
    renderer = deferred(),
    setup = deferred();
  if (!initialSetup) setup.resolve(true);
  const calls = [];
  const surface = {
    begin: (value) => calls.push(["begin", value]),
    progress: (message, phase) => {
      surface.message = message;
      surface.phase = phase;
    },
    rendering: () => calls.push(["rendering"]),
    ready: () => calls.push(["ready"]),
    stopped: () => calls.push(["stopped"]),
    failed: (failure) => {
      surface.failure = failure;
      calls.push(["failed"]);
    },
  };
  const updates = {
    initialize: () => setup.promise,
    subscribe(listener) {
      this.listener = listener;
      listener({ message: "Versionsprüfung" });
      return () => {};
    },
    attachShutdown(shutdown) {
      this.shutdown = shutdown;
    },
    async runRuntimeStart(start) {
      await start();
      return true;
    },
    async restartCurrent() {
      calls.push(["safe-restart"]);
    },
  };
  const session = {
    started: false,
    pendingStartupRecovery: false,
    subscribeStartup(listener) {
      this.listener = listener;
      return () => {};
    },
    async start() {
      await runtime.promise;
      this.started = true;
    },
    async shutdownForUpdate() {
      calls.push(["saved-shutdown"]);
    },
    reloadAfterStartupFailure() {
      calls.push(["failed-start-reload"]);
    },
    reloadSaved() {
      calls.push(["saved-state-reload"]);
    },
  };
  const factory = {
    async loadAssets() {
      calls.push(["assets"]);
      return {};
    },
    createSession() {
      calls.push(["session"]);
      return session;
    },
    createFrontend() {
      calls.push(["frontend"]);
      return {
        initialize: () => renderer.promise,
        destroy: () => calls.push(["destroy"]),
      };
    },
  };
  const owner = new StartupCoordinator(
    updates,
    surface,
    factory,
    migration,
    () => 10,
  );
  return {
    runtime,
    renderer,
    setup,
    calls,
    surface,
    updates,
    session,
    factory,
    owner,
    finished: owner.start(),
  };
}

test("durable startup and renderer must both complete before the one room reveal", async () => {
  const game = boot();
  await turn();
  assert.deepEqual(game.calls, [["begin", false], ["assets"], ["session"]]);
  assert.equal(game.owner.start(), game.finished);
  game.session.listener({ phase: "flushing-save", message: "Speicherung" });
  assert.equal(game.surface.message, "Speicherung");
  game.runtime.resolve();
  await turn();
  assert.deepEqual(game.calls.slice(-2), [["frontend"], ["rendering"]]);
  game.renderer.resolve();
  await game.finished;
  assert.deepEqual(game.calls.at(-1), ["ready"]);
});

test("failed startup retains explicit retry and structured stage diagnostics", async () => {
  const game = boot();
  await turn();
  game.session.listener({
    phase: "restoring-save",
    message: "Speicher öffnen",
  });
  game.runtime.reject(new Error("Zeitgrenze"));
  await game.finished;
  assert.equal(game.surface.failure.message, "Zeitgrenze");
  assert.equal(
    JSON.parse(game.surface.failure.diagnostics).phase,
    "restoring-save",
  );
  game.surface.failure.retry();
  assert.deepEqual(game.calls.at(-1), ["failed-start-reload"]);
  assert.ok(!game.calls.some((row) => row[0] === "frontend"));
});

test("legacy migration never creates graphics or a save runtime", async () => {
  const game = boot({ migration: true });
  await game.finished;
  assert.deepEqual(game.calls, [["begin", true]]);
});

test("unknown request recovery is explicit and never replays the action", async () => {
  const game = boot();
  await turn();
  game.session.pendingStartupRecovery = true;
  game.runtime.reject(new Error("Ungeklärt"));
  await game.finished;
  game.surface.failure.recoverSaved();
  assert.deepEqual(game.calls.at(-1), ["saved-state-reload"]);
});

test("first cache installation precedes asset and save work", async () => {
  const game = boot({ initialSetup: true });
  await turn();
  game.updates.listener({ message: "Erste Einrichtung" });
  assert.equal(game.surface.message, "Erste Einrichtung");
  assert.deepEqual(game.calls, [["begin", false]]);
  game.setup.resolve(true);
  await turn();
  game.runtime.resolve();
  game.renderer.resolve();
  await game.finished;
  assert.deepEqual(game.calls.at(-1), ["ready"]);
});

test("safe update during renderer initialization fences its late result", async () => {
  const game = boot();
  await turn();
  game.runtime.resolve();
  await turn();
  await game.updates.shutdown();
  game.renderer.resolve();
  await game.finished;
  assert.deepEqual(game.calls.slice(-3), [
    ["saved-shutdown"],
    ["destroy"],
    ["stopped"],
  ]);
  assert.ok(!game.calls.some((row) => row[0] === "ready"));
});

test("failed save handoff cannot stop or reveal the room", async () => {
  const game = boot();
  await turn();
  game.runtime.resolve();
  await turn();
  game.session.shutdownForUpdate = async () => {
    throw new Error("Flush failed");
  };
  await assert.rejects(game.updates.shutdown(), /Flush failed/);
  assert.ok(!game.calls.some((row) => row[0] === "stopped"));
  game.renderer.resolve();
  await game.finished;
  assert.deepEqual(game.calls.at(-1), ["ready"]);
});

test("update during pending asset load stops before a late factory can create its writer", async () => {
  const game = boot({ initialSetup: true });
  const assets = deferred();
  game.factory.loadAssets = () => assets.promise;
  game.setup.resolve(true);
  await turn();
  await game.updates.shutdown();
  assets.resolve({});
  await game.finished;
  assert.deepEqual(game.calls, [["begin", false], ["stopped"]]);
});
