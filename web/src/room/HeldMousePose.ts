import type { PresentationView } from "../bridge/contracts.ts";
import { carryAttachment } from "./CarryAttachment.ts";
import { MOUSE_FLOOR_SCALE } from "./ObjectPlacement.ts";
import {
  floorPoint,
  numeric,
  values,
  wording,
  type Data,
} from "../ui/model.ts";

export interface HeldMousePose {
  x: number;
  y: number;
  scaleX: number;
  scaleY: number;
  layerOffset: number;
  mode: "paw" | "floor" | "carry";
}

/** Present custody through the real activity, rather than inventing mouth sockets. */
export function heldMousePose(input: {
  instanceId: string;
  toy: PresentationView["toy"];
  clipId: string;
  clip: Data;
  frame: number;
  mirror: boolean;
  actor: { x: number; y: number };
  itemAnchor: { x: number; y: number };
  carry: Data;
  playContact: Data;
  floorSupported: boolean;
}): HeldMousePose | null {
  const { toy, playContact } = input;
  if (!toy || toy.instance_id !== input.instanceId) return null;
  const carry = carryAttachment(
    input.clip,
    input.carry,
    input.frame,
    input.mirror,
    input.actor,
    input.itemAnchor,
  );
  if (carry) return { ...carry, layerOffset: 0.3, mode: "carry" };
  if (input.floorSupported) {
    const paw = values(playContact.pawNative);
    const pivot = values(playContact.pivotNative);
    if (
      wording(playContact.clip) !== "attack" ||
      wording(playContact.targetAsset) !== "room.mouse" ||
      playContact.sourceAlphaVerified !== true ||
      [paw, pivot].some((point) => point.length !== 2)
    )
      return null;
    const sign = input.mirror ? -1 : 1;
    const actorScale = numeric(playContact.scale, 0.7);
    // Opaque upper-back pixel[20,4] leaves the mouse body below the full paws.
    // The old body-centre contact[20,16] hid most of the toy under Attack0--2.
    const contact = { x: 20, y: 4 };
    const halfWidth = input.itemAnchor.x * MOUSE_FLOOR_SCALE;
    let x = Math.max(
      halfWidth,
      Math.min(
        180 - halfWidth,
        input.actor.x +
          sign *
            ((numeric(paw[0]) - numeric(pivot[0])) * actorScale +
              (input.itemAnchor.x - contact.x) * MOUSE_FLOOR_SCALE),
      ),
    );
    const y = Math.min(
      320,
      input.actor.y +
        (numeric(paw[1]) - numeric(pivot[1])) * actorScale +
        (input.itemAnchor.y - contact.y) * MOUSE_FLOOR_SCALE,
    );
    if (!floorPoint(x, y)) x = input.actor.x;
    if (!floorPoint(x, y)) return null;
    return {
      x,
      y,
      scaleX: sign * MOUSE_FLOOR_SCALE,
      scaleY: MOUSE_FLOOR_SCALE,
      layerOffset: -0.1,
      mode:
        ["paw", "autoplay"].includes(toy.phase) && input.clipId === "attack"
          ? "paw"
          : "floor",
    };
  }
  return null;
}
