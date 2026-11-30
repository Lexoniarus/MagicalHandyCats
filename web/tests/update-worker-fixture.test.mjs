import assert from "node:assert/strict";
import test from "node:test";
import { updateWorkerBootstrap } from "../browser-tests/update-worker-fixture.ts";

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
