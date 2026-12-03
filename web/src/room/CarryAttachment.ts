import { numeric, record, values, type Data } from "../ui/model.ts";

/** Place the same carried sprite at a measured source-cell socket. */
export function carryAttachment(
  clip: Data,
  carry: Data,
  frame: number,
  mirror: boolean,
  actor: { x: number; y: number },
  itemAnchor: { x: number; y: number },
): { x: number; y: number; scaleX: number; scaleY: number } | null {
  const socket = values(values(record(clip.sockets).mouth)[frame]);
  if (socket.length !== 2) return null;
  const pivot = values(clip.pivot);
  const grip = values(carry.gripNative);
  if (pivot.length !== 2 || grip.length !== 2) return null;
  const scale = numeric(carry.scale, 0.4);
  const sign = mirror ? -1 : 1;
  return {
    x:
      actor.x +
      sign *
        ((numeric(socket[0]) - numeric(pivot[0])) * 0.7 +
          (itemAnchor.x - numeric(grip[0])) * scale),
    y:
      actor.y +
      (numeric(socket[1]) - numeric(pivot[1])) * 0.7 +
      (itemAnchor.y - numeric(grip[1])) * scale,
    scaleX: sign * scale,
    scaleY: scale,
  };
}
