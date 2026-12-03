import type { MotionView, RoomPoint } from "../bridge/contracts.ts";

/** Sample only the current Python-admitted phase, never predict a landing. */
export function sampleMotion(
  motion: MotionView,
  millisecondsSinceSnapshot: number,
): { point: RoomPoint; frame: number | null; offsetY: number } {
  const elapsed = Math.min(
    motion.duration,
    Math.max(0, motion.phase_elapsed) +
      Math.min(250, Math.max(0, millisecondsSinceSnapshot)) / 1000,
  );
  const progress = motion.duration > 0 ? elapsed / motion.duration : 1;
  const samples = motion.samples;
  let point = motion.to;
  if (samples.length) {
    const first = samples[0]!;
    point = first;
    for (let index = 1; index < samples.length; index++) {
      const before = samples[index - 1]!;
      const after = samples[index]!;
      if (progress > after.progress) {
        point = after;
        continue;
      }
      const interval = after.progress - before.progress;
      const fraction =
        interval > 0
          ? Math.max(0, Math.min(1, (progress - before.progress) / interval))
          : 1;
      point = {
        x: before.x + (after.x - before.x) * fraction,
        depth: before.depth + (after.depth - before.depth) * fraction,
        elevation:
          before.elevation + (after.elevation - before.elevation) * fraction,
      };
      break;
    }
  }
  const frame =
    motion.frame === null
      ? null
      : Math.min(
          motion.frame_end ?? motion.frame,
          (motion.frame_start ?? motion.frame) +
            Math.floor(elapsed / (motion.frame_seconds ?? 0.09)),
        );
  return {
    point: { x: point.x, depth: point.depth, elevation: point.elevation },
    frame,
    offsetY: frame === null ? 0 : (motion.frame_offsets_y?.[frame] ?? 0),
  };
}

/** Visible pixels of a source cell; unchanged sprite pivots remain separate. */
export function alphaBounds(
  pixels: Uint8ClampedArray,
  sheetWidth: number,
  frame: { x: number; y: number; width: number; height: number },
): { x: number; y: number; width: number; height: number } | null {
  let left = frame.width,
    top = frame.height,
    right = -1,
    bottom = -1;
  for (let y = 0; y < frame.height; y++) {
    for (let x = 0; x < frame.width; x++) {
      if (
        (pixels[((frame.y + y) * sheetWidth + frame.x + x) * 4 + 3] ?? 0) < 32
      )
        continue;
      left = Math.min(left, x);
      right = Math.max(right, x);
      top = Math.min(top, y);
      bottom = Math.max(bottom, y);
    }
  }
  return right < 0
    ? null
    : {
        x: left,
        y: top,
        width: right - left + 1,
        height: bottom - top + 1,
      };
}
