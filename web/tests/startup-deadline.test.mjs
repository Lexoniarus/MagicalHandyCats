import assert from "node:assert/strict";
import test from "node:test";
import { startupDeadline } from "../.test-build/src/ui/StartupDeadline.js";

test("asset and renderer stalls fail at their own bounded deadline", async (context) => {
  context.mock.timers.enable({ apis: ["setTimeout"] });
  for (const [phase, duration, message] of [
    ["assets", 120_000, /Katzengrafiken.*rechtzeitig/s],
    ["renderer", 60_000, /Katzenzimmer.*rechtzeitig/s],
  ]) {
    const bounded = startupDeadline(phase, new Promise(() => {}));
    const rejection = assert.rejects(bounded, message);
    context.mock.timers.tick(duration);
    await rejection;
  }
});

test("settled work clears its deadline and preserves the result or original failure", async (context) => {
  context.mock.timers.enable({ apis: ["setTimeout"] });
  assert.equal(
    await startupDeadline("assets", Promise.resolve("loaded")),
    "loaded",
  );
  const cause = new Error("Unsupported renderer");
  await assert.rejects(
    startupDeadline("renderer", Promise.reject(cause)),
    (error) => error === cause,
  );
  context.mock.timers.tick(120_000);
});

test("a late renderer result cannot turn a timed-out startup into success", async (context) => {
  context.mock.timers.enable({ apis: ["setTimeout"] });
  let finish;
  const renderer = new Promise((resolve) => {
    finish = resolve;
  });
  const outcomes = [];
  const bounded = startupDeadline("renderer", renderer).then(
    () => outcomes.push("ready"),
    () => outcomes.push("error"),
  );
  context.mock.timers.tick(60_000);
  await bounded;
  finish();
  await renderer;
  assert.deepEqual(outcomes, ["error"]);
});
