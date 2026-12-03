import { poseDirection } from "../.test-build/src/room/PoseDirection.js";
import assert from "node:assert/strict";
import test from "node:test";
import {
  playbackDefinition,
  playbackFrame,
} from "../.test-build/src/room/AnimationPlayback.js";
import { carryAttachment } from "../.test-build/src/room/CarryAttachment.js";
test("approved frame subsets and reverse recovery preserve explicit source indices", () => {
  const clips = {
    idle: { sequence: [0, 1] },
    dead_1: {
      asset: "pochi.dead_1",
      frames: [1, 2, 3, 4, 5, 6],
      pivot: [32, 64],
    },
  };
  const resolved = playbackDefinition(
    clips,
    {
      recover: {
        clip: "dead_1",
        sequence: [4, 3, 2, 1, 0],
        durationMs: 100,
        maxCycles: 1,
      },
    },
    "dead_1",
    "recover",
  );
  assert.equal(resolved.asset, "pochi.dead_1");
  assert.deepEqual(
    [0, 100, 200, 300, 400, 900].map((time) =>
      playbackFrame(resolved, 6, time),
    ),
    [4, 3, 2, 1, 0, 0],
  );
  assert.deepEqual(
    playbackDefinition(clips, {}, "unknown", "unknown"),
    clips.idle,
  );
});
test("state loops remain unbounded and optional finite loops stop on final source frame", () => {
  const clip = { sequence: [0, 1], durationMs: 100, maxCycles: 3, loop: false };
  assert.equal(playbackFrame(clip, 2, 400), 0);
  assert.equal(playbackFrame(clip, 2, 600), 1);
  assert.equal(
    playbackFrame({ ...clip, maxCycles: 0, loop: true }, 2, 1000),
    0,
  );
  assert.equal(playbackFrame({ sequence: [] }, 0, 100), 0);
  assert.equal(playbackFrame({ sequence: [0, 1] }, 2, 50, [10, 100]), 1);
});
test("measured carry grip follows native head bob and mirrors both object and socket", () => {
  const clip = {
    pivot: [32, 58],
    sockets: {
      mouth: [
        [43, 36],
        [43, 38],
      ],
    },
  };
  const carry = { gripNative: [30, 2], scale: 0.4 };
  const right = carryAttachment(
    clip,
    carry,
    0,
    false,
    { x: 100, y: 200 },
    { x: 26, y: 33 },
  );
  const left = carryAttachment(
    clip,
    carry,
    1,
    true,
    { x: 100, y: 200 },
    { x: 26, y: 33 },
  );
  assert.ok(Math.abs(right.x - 106.1) < 1e-10);
  assert.equal(right.y, 197);
  assert.equal(right.scaleX, 0.4);
  assert.ok(Math.abs(left.x - 93.9) < 1e-10);
  assert.equal(left.y, 198.4);
  assert.equal(left.scaleX, -0.4);
  assert.equal(
    carryAttachment({}, carry, 0, false, { x: 0, y: 0 }, { x: 26, y: 33 }),
    null,
  );
});

test("supported preparation and flight retain the same apparent facing across native source directions", () => {
  assert.equal(poseDirection("idle", 1), -1);
  assert.equal(poseDirection("jump", 1), 1);
  assert.equal(poseDirection("dead_2", -1), -1);
  assert.equal(poseDirection("running", -1), -1);
  assert.equal(poseDirection("future_pose", -1, -1), 1);
});
