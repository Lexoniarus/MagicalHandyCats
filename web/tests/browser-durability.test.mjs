import test from "node:test";
import assert from "node:assert/strict";
import { DurableCommandQueue } from "../.test-build/src/platforms/browser/DurableCommandQueue.js";
function request(name, id = name) {
  return {
    protocol: "cat-room/v1",
    name,
    requestId: id,
    installationId: "installation",
    epoch: "worker",
    args: {},
  };
}
function reply(req, outcome = "ok") {
  return {
    protocol: "cat-room/v1",
    requestId: req.requestId,
    ok: outcome === "ok",
    outcome,
    result: { applied: true },
    snapshot: {
      revision: 1,
      durability: { phase: "ready", error: null, pendingRequestId: null },
    },
  };
}

test("failed IDBFS flush retains the applied reply and blocks later mutations", async () => {
  const applied = [];
  let failures = 1;
  let released = 0;
  const queue = new DurableCommandQueue({
    dispatch: async (req) => {
      applied.push(req.name);
      return reply(req);
    },
    flush: async () => {
      if (failures-- > 0) throw Error("quota");
    },
    releaseNetwork: () => released++,
  });
  const first = await queue.execute(request("care", "first"));
  assert.equal(first.saved, false);
  assert.equal(first.snapshot.durability.phase, "browser_flush_pending");
  assert.equal(released, 0);
  assert.equal((await queue.execute(request("game_open"))).ok, false);
  assert.deepEqual(applied, ["care"]);
  const retried = await queue.execute(request("retry_save"));
  assert.equal(retried.saved, true);
  assert.deepEqual(retried.result, { applied: true });
  assert.deepEqual(applied, ["care"]);
  assert.equal(released, 1);
});

test("a Python pending result resumes only through the retained-save port", async () => {
  const applied = [];
  const queue = new DurableCommandQueue({
    dispatch: async (req) => {
      applied.push(req.name);
      return reply(req, req.name === "care" ? "persistence_pending" : "ok");
    },
    flush: async () => {},
    releaseNetwork: () => {},
  });
  assert.equal(
    (await queue.execute(request("care"))).snapshot.durability.phase,
    "python_save_pending",
  );
  await queue.execute(request("tick"));
  assert.deepEqual(applied, ["care"]);
  assert.equal((await queue.execute(request("retry_save"))).saved, true);
  assert.deepEqual(applied, ["care", "retry_save"]);
});

test("the queue never releases providers or reports saved while flush is outstanding", async () => {
  let finish;
  let released = false;
  let completed = false;
  const queue = new DurableCommandQueue({
    dispatch: async (req) => reply(req),
    flush: () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
    releaseNetwork: () => {
      released = true;
    },
  });
  const result = queue.execute(request("settings")).then((value) => {
    completed = true;
    return value;
  });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(completed, false);
  assert.equal(released, false);
  finish();
  assert.equal((await result).saved, true);
  assert.equal(released, true);
});

test("a rejected command survives a flush retry with its original reconciliation identity", async () => {
  let failures = 1;
  let calls = 0;
  const queue = new DurableCommandQueue({
    dispatch: async (req) => {
      calls++;
      return reply(req, "rejected");
    },
    flush: async () => {
      if (failures-- > 0) throw Error("quota");
    },
    releaseNetwork: () => {},
  });
  await queue.execute(request("care", "original-rejected"));
  const result = await queue.execute(request("retry_save", "retry-id"));
  assert.equal(result.saved, true);
  assert.equal(result.outcome, "rejected");
  assert.equal(result.reconciledRequestId, "original-rejected");
  assert.equal(result.requestId, "retry-id");
  assert.equal(calls, 1);
});

test("Python save retries retain the original user request identity", async () => {
  const queue = new DurableCommandQueue({
    dispatch: async (req) =>
      reply(req, req.name === "care" ? "persistence_pending" : "ok"),
    flush: async () => {},
    releaseNetwork: () => {},
  });
  await queue.execute(request("care", "original-python"));
  const result = await queue.execute(request("retry_save", "new-retry"));
  assert.equal(result.reconciledRequestId, "original-python");
});

test("repeated Python failures keep the first user request identity", async () => {
  let attempts = 0;
  const queue = new DurableCommandQueue({
    dispatch: async (req) =>
      reply(req, ++attempts < 3 ? "persistence_pending" : "ok"),
    flush: async () => {},
    releaseNetwork: () => {},
  });
  await queue.execute(request("care", "original"));
  await queue.execute(request("retry_save", "first-retry"));
  const result = await queue.execute(request("retry_save", "second-retry"));
  assert.equal(result.reconciledRequestId, "original");
});

test("a Python retry followed by browser retry still reconciles the user command", async () => {
  let attempts = 0;
  let failures = 1;
  const queue = new DurableCommandQueue({
    dispatch: async (req) =>
      reply(req, ++attempts === 1 ? "persistence_pending" : "ok"),
    flush: async () => {
      if (failures-- > 0) throw Error("quota");
    },
    releaseNetwork: () => {},
  });
  await queue.execute(request("care", "original"));
  await queue.execute(request("retry_save", "python-retry"));
  const result = await queue.execute(request("retry_save", "browser-retry"));
  assert.equal(result.reconciledRequestId, "original");
  assert.equal(attempts, 2);
});
