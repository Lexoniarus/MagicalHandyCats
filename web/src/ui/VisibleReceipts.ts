/** Local display evidence only; the backend still validates every completion. */
export class VisibleReceipts {
  private visible = new Map<
    string,
    { since: number; attempt: number; pending: boolean }
  >();
  private acknowledged = new Set<string>();

  sample(
    id: string,
    shown: boolean,
    durationMs: number,
    ownerElapsedMs: number,
    now: number,
  ): boolean {
    if (!shown) {
      this.visible.delete(id);
      return false;
    }
    if (this.acknowledged.has(id)) return false;
    let entry = this.visible.get(id);
    if (!entry) {
      entry = { since: now, attempt: -Infinity, pending: false };
      this.visible.set(id, entry);
    }
    if (
      entry.pending ||
      now - entry.since < durationMs ||
      ownerElapsedMs < durationMs ||
      now - entry.attempt < 500
    )
      return false;
    entry.attempt = now;
    entry.pending = true;
    return true;
  }

  complete(id: string, accepted: boolean): void {
    const entry = this.visible.get(id);
    if (entry) entry.pending = false;
    if (accepted) {
      this.acknowledged.add(id);
      if (this.acknowledged.size > 256) {
        const oldest = this.acknowledged.values().next().value;
        if (oldest !== undefined) this.acknowledged.delete(oldest);
      }
      this.visible.delete(id);
    }
  }

  retain(ids: ReadonlySet<string>): void {
    for (const id of this.visible.keys())
      if (!ids.has(id)) this.visible.delete(id);
  }

  reset(): void {
    this.visible.clear();
  }
}
