import type { MotionReceipt, MotionView } from "../bridge/contracts.ts";
import { sampleMotion } from "./motion.ts";

export interface MotionDisplay {
  motion: MotionView;
  point: { x: number; depth: number; elevation: number };
  frame: number | null;
  offsetY: number;
  complete: boolean;
}

/** One monotonic display clock for an entire admitted movement, across polls. */
export class MotionPresenter {
  private plan: MotionView | null = null;
  private key = "";
  private elapsed = 0;
  private last = 0;
  private ready = false;
  private presented = false;
  private pending = new Set<string>();
  private attempts = new Map<string, number>();
  private ended = false;

  update(motion: MotionView | null | undefined, now: number): void {
    if (!motion) {
      this.plan = null;
      this.key = "";
      this.pending.clear();
      this.attempts.clear();
      return;
    }
    const key = `${motion.generation ?? "legacy"}:${motion.id}`;
    if (key !== this.key) {
      this.key = key;
      this.elapsed =
        motion.lifecycle === "planned"
          ? 0
          : (motion.timeline?.elapsed ?? motion.phase_elapsed);
      this.last = now;
      this.ready = false;
      this.presented = false;
      this.ended = false;
      this.pending.clear();
      this.attempts.clear();
    }
    this.plan = motion;
  }

  resetClock(now: number): void {
    this.last = now;
  }

  sample(now: number, visible: boolean): MotionDisplay | null {
    const motion = this.plan;
    if (!motion) return null;
    const delta = Math.max(0, now - this.last) / 1000;
    this.last = now;
    const timeline = motion.timeline;
    const frameDurations =
      timeline?.phases.flatMap((phase) => {
        if (phase.frame_start === null || phase.frame_end === null) return [];
        return [
          phase.duration / Math.max(1, phase.frame_end - phase.frame_start + 1),
        ];
      }) ?? [];
    // A delayed animation frame may slow the display, never skip admitted cells.
    const visibleStep = Math.min(
      0.05,
      ...frameDurations
        .filter((duration) => duration > 0)
        .map((duration) => duration / 2),
    );
    if (visible && motion.lifecycle !== "planned")
      this.elapsed += Math.min(delta, visibleStep);
    if (!timeline) {
      const sample = sampleMotion(
        motion,
        this.elapsed * 1000 - motion.phase_elapsed * 1000,
      );
      return { motion, ...sample, complete: false };
    }
    const elapsed = Math.min(timeline.total_duration, this.elapsed);
    const phase =
      timeline.phases.find((entry) => elapsed < entry.start + entry.duration) ??
      timeline.phases.at(-1);
    if (!phase) return null;
    const frameCount =
      phase.frame_start === null || phase.frame_end === null
        ? 0
        : phase.frame_end - phase.frame_start + 1;
    const effective: MotionView = {
      ...motion,
      facing: timeline.facing,
      phase: phase.name,
      phase_elapsed: Math.max(0, elapsed - phase.start),
      duration: phase.duration,
      frame: phase.frame_start,
      frame_start: phase.frame_start ?? undefined,
      frame_end: phase.frame_end ?? undefined,
      frame_seconds: frameCount ? phase.duration / frameCount : undefined,
      samples:
        phase.name === "flight"
          ? timeline.flight_samples
          : phase.name === "walk"
            ? motion.samples
            : [],
      to: phase.name === "prepare" ? motion.from : motion.to,
    };
    const sample = sampleMotion(effective, 0);
    this.ended = elapsed >= timeline.total_duration;
    return { motion: effective, ...sample, complete: this.ended };
  }

  receipt(
    now: number,
    shown: boolean,
  ): { kind: "motion_ready" | "motion_presented"; args: MotionReceipt } | null {
    const plan = this.plan;
    if (!shown || !plan?.timeline || !plan.episode_id || !plan.generation)
      return null;
    const kind = !this.ready
      ? "motion_ready"
      : this.ended && !this.presented
        ? "motion_presented"
        : null;
    if (
      !kind ||
      this.pending.has(kind) ||
      now - (this.attempts.get(kind) ?? -Infinity) < 500
    )
      return null;
    this.pending.add(kind);
    this.attempts.set(kind, now);
    return {
      kind,
      args: {
        motion_id: plan.id,
        episode_id: plan.episode_id,
        generation: plan.generation,
      },
    };
  }

  complete(
    kind: "motion_ready" | "motion_presented",
    motionId: string,
    accepted: boolean,
    generation?: string,
  ): void {
    if (
      this.plan?.id !== motionId ||
      (generation !== undefined && generation !== this.plan.generation)
    )
      return;
    this.pending.delete(kind);
    if (accepted && kind === "motion_ready") this.ready = true;
    if (accepted && kind === "motion_presented") this.presented = true;
  }
}
