import type { Data } from "../ui/model.ts";
import { numeric, values } from "../ui/model.ts";

/** Resolve approved source frame subsets without changing game state. */
export function playbackDefinition(
  clips: Record<string, Data>,
  profiles: Record<string, Data>,
  clipId: string,
  profileId: string,
): Data {
  const profile = profiles[profileId];
  const clip = clips[clipId] ?? clips.idle ?? {};
  if (!profile) return clip;
  const inherited = clips[String(profile.clip)] ?? clip;
  return { ...inherited, ...profile };
}

/** Explicit source sequence, durations and bounded cosmetic loops. */
export function playbackFrame(
  definition: Data,
  frameCount: number,
  elapsedMs: number,
  suppliedTimings?: number[] | null,
  loopOverride = false,
): number {
  const sequence = values(definition.sequence).length
    ? values(definition.sequence).map((value) => numeric(value))
    : Array.from({ length: frameCount }, (_, index) => index);
  if (!sequence.length) return 0;
  const timings =
    suppliedTimings?.length === sequence.length &&
    suppliedTimings.every((value) => value > 0)
      ? suppliedTimings
      : sequence.map(() => numeric(definition.durationMs, 180));
  const duration = timings.reduce((sum, value) => sum + value, 0) || 1;
  const cycles = numeric(definition.maxCycles, 1);
  const infinite = Boolean(definition.loop || loopOverride);
  const bounded = Math.min(
    Math.max(0, elapsedMs),
    Math.max(0, cycles * duration - 1),
  );
  let elapsed = (infinite ? Math.max(0, elapsedMs) : bounded) % duration;
  let frame = 0;
  while (frame < sequence.length - 1 && elapsed >= (timings[frame] ?? 180))
    elapsed -= timings[frame++] ?? 180;
  return sequence[frame] ?? 0;
}
