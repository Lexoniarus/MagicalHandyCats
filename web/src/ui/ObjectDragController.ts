import type { JsonObject } from "../bridge/contracts.ts";
import { AssetCatalog } from "../room/AssetCatalog.ts";
import { element } from "./dom.ts";
import { itemMarkerText, numeric, record, wording } from "./model.ts";
import {
  ObjectDragSequence,
  type DragCommand,
  type DragPoint,
} from "./ObjectDragSequence.ts";

export interface ObjectDragSurface {
  host: HTMLElement;
  assets: AssetCatalog;
  command: DragCommand;
  point(x: number, y: number): DragPoint | null;
  inspect(item: JsonObject): void;
  done(): void;
}

/** Native pointer ownership. The sequence owns command ordering independently. */
export class ObjectDragController {
  private boundary = new AbortController();
  private owner = document.documentElement;
  private sequence: ObjectDragSequence;
  private latest: { x: number; y: number };
  private dragging = false;
  private finishing = false;
  private ghost: HTMLElement;

  constructor(
    private surface: ObjectDragSurface,
    private item: JsonObject,
    private start: PointerEvent,
  ) {
    this.latest = { x: start.clientX, y: start.clientY };
    this.sequence = new ObjectDragSequence(
      surface.command,
      crypto.randomUUID(),
    );
    const definition = wording(item.definition_id);
    const key =
      definition === "toy_mouse"
        ? "room.mouse"
        : definition === "cat_box"
          ? "room.box-empty"
          : `items.${definition}`;
    this.ghost = surface.assets.has(key)
      ? surface.assets.image(key, "", "item-drag-ghost")
      : element(
          "span",
          "item-drag-ghost item-drag-marker",
          itemMarkerText(definition),
        );
    this.ghost.setAttribute("aria-hidden", "true");
    try {
      this.owner.setPointerCapture(start.pointerId);
    } catch {
      this.cancel();
      return;
    }
    const signal = this.boundary.signal;
    document.addEventListener("pointermove", this.move, {
      capture: true,
      passive: false,
      signal,
    });
    document.addEventListener("pointerup", this.up, { capture: true, signal });
    document.addEventListener("pointercancel", this.cancelPointer, {
      capture: true,
      signal,
    });
    document.addEventListener("visibilitychange", this.hidden, { signal });
    this.owner.addEventListener("lostpointercapture", this.cancelPointer, {
      signal,
    });
    window.addEventListener("blur", this.cancel, { signal });
  }

  get visibleInstanceId(): string {
    return this.dragging && this.ghost.isConnected && !document.hidden
      ? wording(this.item.instance_id)
      : "";
  }

  get active(): boolean {
    return !this.finishing;
  }

  private move = (event: PointerEvent): void => {
    if (event.pointerId !== this.start.pointerId || this.finishing) return;
    this.latest = { x: event.clientX, y: event.clientY };
    if (
      !this.dragging &&
      Math.hypot(
        this.latest.x - this.start.clientX,
        this.latest.y - this.start.clientY,
      ) >= 8
    ) {
      this.dragging = true;
      this.surface.host.append(this.ghost);
      this.sequence.start(
        this.item,
        this.point() ?? {
          x: numeric(record(this.item.position).x, 84),
          depth: numeric(record(this.item.position).depth, 50),
        },
      );
    }
    if (!this.dragging) return;
    event.preventDefault();
    this.ghost.style.transform = `translate(${this.latest.x}px,${this.latest.y}px) translate(-50%,-50%)`;
    const point = this.point();
    if (point) this.sequence.move(point);
  };

  private point(): DragPoint | null {
    return this.surface.point(this.latest.x, this.latest.y);
  }
  private up = (event: PointerEvent): void => {
    if (event.pointerId !== this.start.pointerId) return;
    this.latest = { x: event.clientX, y: event.clientY };
    void this.finish(false);
  };
  private cancelPointer = (event: PointerEvent): void => {
    if (event.pointerId === this.start.pointerId) this.cancel();
  };
  private hidden = (): void => {
    if (document.hidden) this.cancel();
  };
  cancel = (): void => {
    void this.finish(true);
  };

  private async finish(cancelled: boolean): Promise<void> {
    if (this.finishing) return;
    this.finishing = true;
    this.boundary.abort();
    this.ghost.remove();
    if (this.owner.hasPointerCapture(this.start.pointerId))
      this.owner.releasePointerCapture(this.start.pointerId);
    try {
      if (this.dragging) await this.sequence.finish(cancelled, this.point());
      else if (!cancelled) this.surface.inspect(this.item);
    } finally {
      this.surface.done();
    }
  }
}
