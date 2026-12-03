import assert from "node:assert/strict";
import test from "node:test";
import { MotionPresenter } from "../.test-build/src/room/MotionPresenter.js";
const from = { x: 10, depth: 20, elevation: 0 },
  to = { x: 30, depth: 20, elevation: 50 };
const plan = {
  version: 1,
  id: "jump1",
  episode_id: "e1",
  generation: "g1",
  lifecycle: "planned",
  kind: "jump",
  phase: "prepare",
  phase_elapsed: 0,
  duration: 0.1,
  progress: 0,
  from,
  to,
  facing: 1,
  frame: 0,
  samples: [],
  source_support: "floor",
  target_support: "tree_top",
  timeline: {
    version: 2,
    elapsed: 0,
    total_duration: 1,
    facing: 1,
    phases: [
      {
        name: "prepare",
        start: 0,
        duration: 0.1,
        frame_start: 0,
        frame_end: 0,
      },
      {
        name: "flight",
        start: 0.1,
        duration: 0.5,
        frame_start: 0,
        frame_end: 5,
      },
      {
        name: "landing",
        start: 0.6,
        duration: 0.4,
        frame_start: 6,
        frame_end: 9,
      },
    ],
    flight_samples: [
      { progress: 0, ...from },
      { progress: 1, ...to },
    ],
  },
};
test("admitted timeline renders complete landing without phase snapshots", () => {
  const motion = new MotionPresenter();
  motion.update(plan, 0);
  assert.equal(motion.sample(500, true).motion.phase, "prepare");
  const receipt = motion.receipt(500, true);
  assert.equal(receipt.kind, "motion_ready");
  motion.complete(receipt.kind, receipt.args.motion_id, true);
  motion.update({ ...plan, lifecycle: "running" }, 500);
  const seen = new Set();
  for (let time = 516; time <= 1600; time += 16) {
    const sampled = motion.sample(time, true);
    seen.add(`${sampled.motion.phase}:${sampled.frame}`);
    if (time < 1500) assert.equal(motion.receipt(time, true), null);
  }
  for (const cell of [6, 7, 8, 9])
    assert.equal(seen.has(`landing:${cell}`), true);
  assert.equal(motion.receipt(1600, true).kind, "motion_presented");
});
test("polls cannot restart or fast-forward display clock and hidden intervals earn no receipt", () => {
  const motion = new MotionPresenter();
  motion.update({ ...plan, lifecycle: "running" }, 0);
  for (let time = 16; time <= 304; time += 16) motion.sample(time, true);
  motion.update(
    {
      ...plan,
      lifecycle: "awaiting_settle",
      timeline: { ...plan.timeline, elapsed: 1 },
    },
    300,
  );
  assert.equal(motion.sample(400, true).motion.phase, "flight");
  motion.sample(5000, false);
  assert.equal(motion.receipt(5000, false), null);
  assert.equal(motion.sample(5100, true).motion.phase, "flight");
});
test("receipt failure retries within bound and stale motion cannot acknowledge new plan", () => {
  const motion = new MotionPresenter();
  motion.update(plan, 0);
  const receipt = motion.receipt(0, true);
  motion.complete(receipt.kind, receipt.args.motion_id, false);
  assert.equal(motion.receipt(499, true), null);
  assert.equal(motion.receipt(500, true).kind, "motion_ready");
  motion.update({ ...plan, id: "jump2", generation: "g2" }, 600);
  motion.complete("motion_ready", "jump1", true);
  assert.equal(motion.receipt(600, true).args.generation, "g2");
});

test("same motion identifier in a new boot rejects a late previous-generation receipt", () => {
  const motion = new MotionPresenter();
  motion.update(plan, 0);
  motion.receipt(0, true);
  motion.update({ ...plan, generation: "new-boot" }, 100);
  motion.complete("motion_ready", plan.id, true, plan.generation);
  assert.equal(motion.receipt(100, true).kind, "motion_ready");
});
test("visibility boundary resets wall clock before a suspended animation frame resumes", () => {
  const motion = new MotionPresenter();
  motion.update({ ...plan, lifecycle: "running" }, 0);
  for (let time = 16; time <= 304; time += 16) motion.sample(time, true);
  motion.resetClock(100000);
  assert.equal(motion.sample(100001, true).motion.phase, "flight");
});

test("backend cancellation retires the admitted movement and every pending receipt", () => {
  const motion = new MotionPresenter();
  motion.update({ ...plan, lifecycle: "running" }, 0);
  for (let time = 16; time <= 304; time += 16) motion.sample(time, true);
  motion.update(null, 320);
  assert.equal(motion.sample(500, true), null);
  assert.equal(motion.receipt(500, true), null);
});
test("one delayed visible paint cannot skip the landing cells and acknowledge completion", () => {
  const motion = new MotionPresenter();
  motion.update({ ...plan, lifecycle: "running" }, 0);
  motion.receipt(0, true);
  motion.complete("motion_ready", plan.id, true);
  const seen = new Set();
  for (let time = 1000; time <= 40000; time += 1000) {
    const sample = motion.sample(time, true);
    seen.add(`${sample.motion.phase}:${sample.frame}`);
    if (sample.complete) break;
    assert.equal(motion.receipt(time, true), null);
  }
  for (const cell of [6, 7, 8, 9])
    assert.equal(seen.has(`landing:${cell}`), true);
  assert.equal(motion.receipt(40001, true).kind, "motion_presented");
});
