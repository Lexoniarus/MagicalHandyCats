import assert from "node:assert/strict";
import test from "node:test";
import {
  restoreRestingObject,
  boxTransitionForeground,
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
      boxTransitionForeground({ recipe, contact_object: "box1" }, box),
      true,
    );
  for (const motion of [
    undefined,
    { recipe: "support", contact_object: "box1" },
    { recipe: "box_enter", contact_object: "other" },
  ])
    assert.equal(boxTransitionForeground(motion, box), false);
  assert.equal(
    boxTransitionForeground(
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
