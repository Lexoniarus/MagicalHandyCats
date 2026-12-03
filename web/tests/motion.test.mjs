import assert from "node:assert/strict";
import test from "node:test";
import { alphaBounds, sampleMotion } from "../.test-build/src/room/motion.js";

const flight = {
  version: 1,
  id: "jump-1",
  kind: "jump",
  phase: "flight",
  phase_elapsed: 0,
  duration: 0.54,
  progress: 0,
  from: { x: 70, depth: 83, elevation: 0 },
  to: { x: 32, depth: 83, elevation: 102 },
  facing: -1,
  frame: 0,
  frame_start: 0,
  frame_end: 5,
  frame_seconds: 0.09,
  source_support: "tree_entry",
  target_support: "tree_top",
  samples: [
    { progress: 0, x: 70, depth: 83, elevation: 0 },
    { progress: 0.5, x: 70, depth: 83, elevation: 102 },
    { progress: 1, x: 32, depth: 83, elevation: 102 },
  ],
};

test("flight interpolation follows admitted exterior samples, not a platform shortcut", () => {
  const first = sampleMotion(flight, 200);
  assert.equal(first.point.x, 70);
  assert.ok(first.point.elevation > 70);
  const inbound = sampleMotion({ ...flight, phase_elapsed: 0.27 }, 135);
  assert.equal(inbound.point.elevation, 102);
  assert.ok(Math.abs(inbound.point.x - 51) < 1e-9);
});

test("render time never advances a flight into a backend-unconfirmed landing", () => {
  const last = sampleMotion({ ...flight, phase_elapsed: 0.5 }, 9000);
  assert.deepEqual(last.point, flight.to);
  assert.equal(last.frame, 5);
  const preparation = sampleMotion(
    {
      ...flight,
      phase: "prepare",
      duration: 0.09,
      frame: null,
      samples: [
        { progress: 0, ...flight.from },
        { progress: 1, ...flight.from },
      ],
    },
    500,
  );
  assert.equal(preparation.frame, null);
  assert.deepEqual(preparation.point, flight.from);
});

test("landing retains target contact and preserves supplied frame registration", () => {
  const offsets = Array.from({ length: 12 }, (_, index) => index / 10);
  const result = sampleMotion(
    {
      ...flight,
      phase: "landing",
      frame: 6,
      frame_start: 6,
      frame_end: 11,
      samples: [
        { progress: 0, ...flight.to },
        { progress: 1, ...flight.to },
      ],
      frame_offsets_y: offsets,
    },
    180,
  );
  assert.deepEqual(result.point, flight.to);
  assert.equal(result.frame, 8);
  assert.equal(result.offsetY, 0.8);
});

test("alpha bounds measure the selected source cell without moving its pivot", () => {
  const data = new Uint8ClampedArray(8 * 4 * 4);
  for (const [x, y, alpha] of [
    [5, 1, 255],
    [6, 3, 40],
    [4, 0, 12],
  ])
    data[(y * 8 + x) * 4 + 3] = alpha;
  assert.deepEqual(alphaBounds(data, 8, { x: 4, y: 0, width: 4, height: 4 }), {
    x: 1,
    y: 1,
    width: 2,
    height: 3,
  });
  assert.equal(alphaBounds(data, 8, { x: 0, y: 0, width: 4, height: 4 }), null);
});
