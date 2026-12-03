/** Display-only speech geometry and evidence; never changes pet state or time. */
export interface SpeechBounds {
  x: number;
  y: number;
  width: number;
  height: number;
  visible?: boolean;
}

const EXPRESSION_EMOTES: Readonly<Record<string, string>> = {
  positive: "faceHappy",
  questioning: "question",
  worried: "cloud",
  downcast: "faceSad",
  firm: "anger",
};

export function speechEmote(authored: unknown, expression: unknown): string {
  if (typeof authored === "string" && authored) return authored;
  return typeof expression === "string"
    ? (EXPRESSION_EMOTES[expression] ?? "")
    : "";
}

export function bubblePosition(
  pet: SpeechBounds,
  bubble: { width: number; height: number },
  viewport: { width: number; height: number },
): { x: number; y: number; tailX: number; side: string } {
  const margin = 8;
  const center = pet.x + pet.width / 2;
  const maxX = Math.max(margin, viewport.width - bubble.width - margin);
  const maxY = Math.max(margin, viewport.height - bubble.height - margin);
  const clampX = (x: number): number => Math.max(margin, Math.min(maxX, x));
  const above = {
    x: clampX(center - bubble.width / 2),
    y: pet.y - bubble.height - 10,
    side: "above",
  };
  const right = {
    x: pet.x + pet.width + 10,
    y: Math.max(margin, pet.y),
    side: "right",
  };
  const left = {
    x: pet.x - bubble.width - 10,
    y: Math.max(margin, pet.y),
    side: "left",
  };
  const candidates = [above, right, left];
  const fitted = candidates.find(
    (p) => p.x >= margin && p.x <= maxX && p.y >= margin && p.y <= maxY,
  );
  const selected = fitted ?? above;
  const x = clampX(selected.x);
  return {
    x,
    y: Math.max(margin, Math.min(maxY, selected.y)),
    tailX: Math.max(10, Math.min(bubble.width - 10, center - x)),
    side: selected.side,
  };
}

/** A cue must survive a visible paint; authored reading duration stays in Python. */
export class SpeechEvidence {
  private id = -1;
  private since = 0;
  private acknowledged = new Set<number>();
  private pending = new Set<number>();

  has(id: number): boolean {
    return this.acknowledged.has(id);
  }

  sample(id: number, visible: boolean, now: number): boolean {
    if (!visible) {
      this.id = -1;
      return false;
    }
    if (id !== this.id) {
      this.id = id;
      this.since = now;
    }
    if (
      this.acknowledged.has(id) ||
      this.pending.has(id) ||
      now - this.since < 250
    )
      return false;
    this.pending.add(id);
    return true;
  }

  complete(id: number, success: boolean): void {
    this.pending.delete(id);
    if (success) this.acknowledged.add(id);
  }
}

/** Every page must independently survive a visible paint before cue completion. */
export class SpeechPagesEvidence {
  private cue = -1;
  private pages = new SpeechEvidence();
  private seen = new Set<number>();

  sample(
    id: number,
    page: number,
    count: number,
    visible: boolean,
    now: number,
  ): boolean {
    if (id !== this.cue) {
      this.cue = id;
      this.pages = new SpeechEvidence();
      this.seen.clear();
    }
    if (this.pages.sample(page, visible, now)) {
      this.pages.complete(page, true);
      this.seen.add(page);
    }
    return this.seen.size === count;
  }

  has(id: number, page: number): boolean {
    return this.cue === id && this.seen.has(page);
  }
}
