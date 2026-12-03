import assert from "node:assert/strict";
import test from "node:test";
import { heldMousePose } from "../.test-build/src/room/HeldMousePose.js";
import {
  floorPoint,
  physicalPlayIsShown,
} from "../.test-build/src/ui/model.js";
import { VisibleReceipts } from "../.test-build/src/ui/VisibleReceipts.js";
const contact = {
  clip: "attack",
  targetAsset: "room.mouse",
  pawNative: [41, 51],
  pivotNative: [32, 58],
  scale: 0.7,
  sourceAlphaVerified: true,
};
const base = {
  instanceId: "same-mouse",
  toy: {
    instance_id: "same-mouse",
    phase: "autoplay",
    home: { x: 23.4, depth: 125.2 },
    joint: false,
    elapsed: 0,
  },
  clipId: "attack",
  clip: { pivot: [32, 58] },
  frame: 0,
  mirror: false,
  actor: { x: 80, y: 290 },
  itemAnchor: { x: 26, y: 33 },
  carry: { gripNative: [12, 3], scale: 0.28 },
  playContact: contact,
  floorSupported: true,
};

test("all five real Attack frames without mouth sockets show the same mouse under the intact paws", () => {
  for (const mirror of [false, true])
    for (let frame = 0; frame < 5; frame++) {
      const pose = heldMousePose({ ...base, mirror, frame });
      assert.equal(pose.mode, "paw");
      assert.equal(pose.layerOffset < 0, true);
      assert.ok(Math.abs(pose.x - (80 + (mirror ? -8.7 : 8.7))) < 1e-10);
      assert.ok(Math.abs(pose.y - 296.7) < 1e-10);
      assert.equal(pose.scaleX, mirror ? -0.4 : 0.4);
      assert.equal(pose.scaleY, 0.4);
    }
});
test("visible held-mouse Attack can qualify a real play unit rather than permanently failing target visibility", () => {
  const pose = heldMousePose(base);
  const view = {
    room: { moving: false },
    presentation: {
      toy: base.toy,
      physical_play: {
        kind: "toy",
        id: "toy-e:1",
        episode_id: "toy-e",
        unit: 1,
        maximum_units: 2,
      },
    },
  };
  const receipts = new VisibleReceipts();
  const shown = pose !== null && physicalPlayIsShown(view, "attack");
  assert.equal(shown, true);
  assert.equal(receipts.sample("toy-e:1", shown, 5000, 0, 0), false);
  assert.equal(receipts.sample("toy-e:1", shown, 5000, 5000, 5000), true);
});
test("Chilling investigation and bound floor reactions remain visible without fabricated mouth sockets", () => {
  for (const clipId of [
    "chilling",
    "dance",
    "excited",
    "hurt",
    "crying",
    "dead_1",
  ]) {
    const pose = heldMousePose({
      ...base,
      clipId,
      clip: { pivot: [32, 64] },
      toy: { ...base.toy, phase: "investigate" },
    });
    assert.equal(pose.mode, "floor");
    assert.equal(pose.layerOffset < 0, true);
    assert.ok(floorPoint(pose.x, pose.y));
  }
  const receipts = new VisibleReceipts();
  const pose = heldMousePose({
    ...base,
    clipId: "chilling",
    toy: { ...base.toy, phase: "investigate" },
  });
  assert.equal(receipts.sample("inspect-1", pose !== null, 1000, 0, 0), false);
  assert.equal(
    receipts.sample("inspect-1", pose !== null, 1000, 1000, 1000),
    true,
  );
});
test("return keeps the measured mouth grip and rejects missing provenance or foreign instance", () => {
  const clip = { pivot: [32, 58], sockets: { mouth: [[43, 36]] } };
  const pose = heldMousePose({
    ...base,
    clipId: "running",
    clip,
    toy: { ...base.toy, phase: "return" },
    floorSupported: false,
  });
  assert.equal(pose.mode, "carry");
  assert.equal(pose.layerOffset > 0, true);
  assert.equal(pose.scaleX, 0.28);
  assert.equal(
    heldMousePose({ ...base, toy: { ...base.toy, instance_id: "other" } }),
    null,
  );
  assert.equal(
    heldMousePose({
      ...base,
      playContact: { ...contact, sourceAlphaVerified: false },
    }),
    null,
  );
  assert.equal(heldMousePose({ ...base, floorSupported: false }), null);
});
test("floor fallback remains within the admitted floor at room edges", () => {
  const pose = heldMousePose({ ...base, actor: { x: 172, y: 319 } });
  assert.ok(floorPoint(pose.x, pose.y));
  assert.equal(pose.y, 320);
  assert.ok(pose.x + 0.4 * 26 <= 180);
});
