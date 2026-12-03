import type { MotionView, PresentationView } from "../bridge/contracts.ts";

export const MOUSE_FLOOR_SCALE = 0.4;

/** Minimal sprite port keeps custody display restoration independently testable. */
export interface ObjectSpriteDisplay {
  scale: { set(x: number, y?: number): unknown };
  visible: boolean;
}

/** A carried object regains its canonical floor size and orientation on release. */
export function restoreRestingObject(
  sprite: ObjectSpriteDisplay,
  definition: string,
): void {
  sprite.scale.set(definition === "toy_mouse" ? MOUSE_FLOOR_SCALE : 0.7);
  sprite.visible = true;
}

/** The reviewed front/base fragment of the existing 64-pixel cardboard artwork. */
export const BOX_FRONT = {
  x: 0,
  y: 44,
  width: 64,
  height: 18,
  pivotX: 32,
  pivotY: 17,
} as const;

/** Only the same real box's admitted hop receives its measured front fragment. */
export function boxTransitionForeground(
  motion: MotionView | null | undefined,
  box: PresentationView["box"],
): boolean {
  return Boolean(
    box?.transitioning &&
    !box.occupied &&
    motion &&
    ["box_enter", "box_exit"].includes(motion.recipe ?? "") &&
    motion.contact_object === box.instance_id,
  );
}
