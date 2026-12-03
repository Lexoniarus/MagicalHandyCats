/** Recognize actual UI interaction without treating rendering or polling as input. */
export interface ActivityEvent {
  type: string;
  isTrusted: boolean;
  key?: string;
  buttons?: number;
}

const MODIFIER_KEYS = new Set([
  "Shift",
  "Control",
  "Alt",
  "Meta",
  "AltGraph",
  "Fn",
  "FnLock",
  "Hyper",
  "Super",
]);
const INPUT_EVENTS = new Set([
  "pointerdown",
  "pointerup",
  "keydown",
  "keyup",
  "input",
  "change",
  "wheel",
  "compositionstart",
  "compositionupdate",
  "compositionend",
]);

/** At most one durable activity notice per second, with no deferred mutations. */
export class InputActivity {
  private lastNotice = -Infinity;

  sample(event: ActivityEvent, now: number): boolean {
    if (!event.isTrusted || !Number.isFinite(now)) return false;
    if (event.type === "pointermove") {
      if (!event.buttons) return false;
    } else if (!INPUT_EVENTS.has(event.type)) return false;
    if (
      (event.type === "keydown" || event.type === "keyup") &&
      MODIFIER_KEYS.has(event.key ?? "")
    )
      return false;
    if (now - this.lastNotice < 1000) return false;
    this.lastNotice = now;
    return true;
  }
}
