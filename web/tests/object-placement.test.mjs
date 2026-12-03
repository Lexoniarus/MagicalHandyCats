import assert from "node:assert/strict";
import test from "node:test";
import {
  restoreRestingObject,
  boxTransitionForeground,
  boxTransitionActive,
  BOX_FRONT,
} from "../.test-build/src/room/ObjectPlacement.js";

test("same carried mouse regains original floor size, direction and visibility on put-down", () => {
  const sprite = {
    scale: {
      x: -0.28,
      y: 0.28,
      set(x, y = x) {
        this.x = x;
        this.y = y;
      },
    },
    visible: false,
  };
  restoreRestingObject(sprite, "toy_mouse");
  assert.equal(sprite.scale.x, 0.4);
  assert.equal(sprite.scale.y, 0.4);
  assert.equal(sprite.visible, true);
  sprite.scale.set(0.4);
  restoreRestingObject(sprite, "dry_food");
  assert.equal(sprite.scale.x, 0.7);
});
test("both same-instance box hops use only reviewed front rows while ordinary walking and composite occupancy do not", () => {
  const box = { instance_id: "box1", occupied: false, transitioning: true };
  for (const recipe of ["box_enter", "box_exit"])
    assert.equal(
      boxTransitionActive({ recipe, contact_object: "box1" }, box),
      true,
    );
  for (const motion of [
    undefined,
    { recipe: "support", contact_object: "box1" },
    { recipe: "box_enter", contact_object: "other" },
  ])
    assert.equal(boxTransitionActive(motion, box), false);
  assert.equal(
    boxTransitionActive(
      { recipe: "box_enter", contact_object: "box1" },
      { ...box, occupied: true },
    ),
    false,
  );
  assert.deepEqual(BOX_FRONT, {
    x: 0,
    y: 44,
    width: 64,
    height: 18,
    pivotX: 32,
    pivotY: 17,
  });
  assert.equal(BOX_FRONT.y + BOX_FRONT.pivotY, 61);
});

test("entry stays in front during outside preparation and takeoff, then crosses the measured rim", () => {
  const box = { instance_id: "box1", occupied: false, transitioning: true };
  const motion = { recipe: "box_enter", contact_object: "box1" };
  for (const outside of [48, 47, 40, 36.001])
    assert.equal(boxTransitionForeground(motion, box, outside, 28), false);
  for (const inside of [36, 35.999, 32, 28])
    assert.equal(boxTransitionForeground(motion, box, inside, 28), true);
});
test("exit retains the wall while inside and releases it after crossing, including full outside landing", () => {
  const box = { instance_id: "box1", occupied: false, transitioning: true };
  const motion = { recipe: "box_exit", contact_object: "box1" };
  for (const inside of [28, 32, 35.999, 36])
    assert.equal(boxTransitionForeground(motion, box, inside, 28), true);
  for (const outside of [36.001, 40, 47, 48])
    assert.equal(boxTransitionForeground(motion, box, outside, 28), false);
});
test("rim ownership follows interpolated actor and current World box depth, never an old station or screen elevation", () => {
  const box = { instance_id: "box1", occupied: false, transitioning: true };
  const motion = { recipe: "box_enter", contact_object: "box1" };
  assert.equal(boxTransitionForeground(motion, box, 64, 55), false);
  assert.equal(boxTransitionForeground(motion, box, 63, 55), true);
  assert.equal(
    boxTransitionForeground(motion, { ...box, occupied: true }, 55, 55),
    false,
  );
  assert.equal(
    boxTransitionForeground(
      { ...motion, contact_object: "other" },
      box,
      55,
      55,
    ),
    false,
  );
  assert.equal(boxTransitionForeground(motion, box, NaN, 55), false);
});
