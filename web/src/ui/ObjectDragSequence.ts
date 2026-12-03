import type { CommandReply, JsonObject } from "../bridge/contracts.ts";

export type DragPoint = {
  x: number;
  depth: number;
  height?: number;
  offer?: boolean;
};
export type DragCommand = (
  name: string,
  args: JsonObject,
) => Promise<CommandReply | undefined>;

/** Serial gesture fence: start, coalesced latest target, final target, one terminal. */
export class ObjectDragSequence {
  private latest: DragPoint | null = null;
  private sent = "";
  private tail: Promise<void> = Promise.resolve();
  private ending = false;
  private draining = false;
  private cancelled = false;
  private accepted = false;
  private failed = false;

  constructor(
    private command: DragCommand,
    readonly id: string,
  ) {}

  start(item: JsonObject, point: DragPoint): void {
    this.latest = point;
    this.tail = this.command("object_drag_start", {
      instance_id: item.instance_id ?? "",
      revision: item.revision ?? 0,
      gesture_id: this.id,
      ...point,
    })
      .then((reply) => {
        this.accepted = Boolean(
          reply?.ok &&
          (reply.result as JsonObject | undefined)?.accepted !== false,
        );
        this.failed = !this.accepted;
      })
      .catch(() => {
        this.failed = true;
      });
  }

  move(point: DragPoint): void {
    if (this.ending || this.failed) return;
    this.latest = point;
    if (this.draining) return;
    this.draining = true;
    this.tail = this.tail
      .then(async () => {
        do {
          await this.flush();
        } while (
          !this.cancelled &&
          !this.failed &&
          this.accepted &&
          JSON.stringify(this.latest) !== this.sent
        );
      })
      .finally(() => {
        this.draining = false;
      });
  }

  private async flush(): Promise<void> {
    if (!this.accepted || this.failed || this.cancelled || !this.latest) return;
    const point = this.latest;
    const signature = JSON.stringify(point);
    if (signature === this.sent) return;
    this.sent = signature;
    try {
      const reply = await this.command("object_drag_move", {
        gesture_id: this.id,
        ...point,
      });
      if (
        !reply?.ok ||
        (reply.result as JsonObject | undefined)?.accepted === false
      )
        this.failed = true;
    } catch {
      this.failed = true;
    }
  }

  async finish(cancelled: boolean, point: DragPoint | null): Promise<void> {
    if (this.ending) return;
    this.ending = true;
    this.cancelled = cancelled || !point;
    this.latest = point ?? this.latest;
    await this.tail;
    if (!this.accepted) return;
    if (!cancelled && point && !this.failed) await this.flush();
    const cancel = cancelled || !point || this.failed;
    // Cancellation lets the backend select a safe location; only a drop has a target.
    await this.command(
      cancel ? "object_drag_cancel" : "object_drag_drop",
      cancel
        ? { gesture_id: this.id }
        : { gesture_id: this.id, ...(point ?? {}) },
    ).catch(() => undefined);
  }
}
