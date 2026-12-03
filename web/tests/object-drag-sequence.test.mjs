import assert from "node:assert/strict";
import test from "node:test";
import { ObjectDragSequence } from "../.test-build/src/ui/ObjectDragSequence.js";
const ok = { ok: true, result: { accepted: true } };
function deferred() {
  let resolve;
  const promise = new Promise((done) => {
    resolve = done;
  });
  return { promise, resolve };
}
test("drop waits for start, coalesces movement and fences terminal after final target", async () => {
  const calls = [];
  const gate = deferred();
  const drag = new ObjectDragSequence(async (name, args) => {
    calls.push([name, args]);
    return name === "object_drag_start" ? gate.promise : ok;
  }, "g1");
  drag.start({ instance_id: "mouse", revision: 1 }, { x: 10, depth: 20 });
  drag.move({ x: 20, depth: 20 });
  drag.move({ x: 30, depth: 20 });
  const finish = drag.finish(false, { x: 40, depth: 20 });
  drag.move({ x: 999, depth: 20 });
  assert.equal(calls.length, 1);
  gate.resolve(ok);
  await finish;
  assert.deepEqual(
    calls.map(([name]) => name),
    ["object_drag_start", "object_drag_move", "object_drag_drop"],
  );
  assert.equal(calls[1][1].x, 40);
  assert.equal(calls[2][1].x, 40);
});
test("terminal waits for in-flight move before sending final point", async () => {
  const calls = [];
  const gate = deferred();
  const drag = new ObjectDragSequence(async (name, args) => {
    calls.push([name, args]);
    return name === "object_drag_move" && args.x === 20 ? gate.promise : ok;
  }, "g2");
  drag.start({ instance_id: "mouse" }, { x: 10, depth: 20 });
  drag.move({ x: 20, depth: 20 });
  await new Promise((done) => setImmediate(done));
  const finish = drag.finish(false, { x: 50, depth: 20 });
  assert.equal(calls.at(-1)[0], "object_drag_move");
  gate.resolve(ok);
  await finish;
  assert.deepEqual(
    calls.map(([name, args]) => [name, args.x]),
    [
      ["object_drag_start", 10],
      ["object_drag_move", 20],
      ["object_drag_move", 50],
      ["object_drag_drop", 50],
    ],
  );
});
test("failed movement cancels once instead of dropping; rejected start never transfers custody", async () => {
  const calls = [];
  const drag = new ObjectDragSequence(async (name) => {
    calls.push(name);
    return name === "object_drag_move" ? undefined : ok;
  }, "g3");
  drag.start({ instance_id: "mouse" }, { x: 10, depth: 20 });
  drag.move({ x: 20, depth: 20 });
  await new Promise((done) => setImmediate(done));
  await drag.finish(false, { x: 30, depth: 20 });
  await drag.finish(true, null);
  assert.deepEqual(calls, [
    "object_drag_start",
    "object_drag_move",
    "object_drag_cancel",
  ]);
  const rejected = new ObjectDragSequence(async (name) => {
    calls.push(name);
    return { ok: true, result: { accepted: false } };
  }, "g4");
  rejected.start({ instance_id: "mouse" }, { x: 1, depth: 2 });
  rejected.move({ x: 3, depth: 4 });
  await rejected.finish(true, null);
  assert.equal(calls.at(-1), "object_drag_start");
});
