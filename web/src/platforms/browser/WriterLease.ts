/** A document-lifetime lock fences workers, including long flushes and suspension. */
export class WriterLease {
  private lockHeld = false;
  private releaseLock: (() => void) | null = null;
  private completion: Promise<void> | null = null;

  get held(): boolean {
    return this.lockHeld;
  }

  async acquire(): Promise<void> {
    // Expiring leases cannot safely fence a suspended writer during an IDBFS flush.
    if (!navigator.locks)
      throw new Error(
        "Dieser Browser unterstützt keine sichere Spielstandsperre. Bitte aktualisiere deinen Browser.",
      );
    if (this.completion)
      throw new Error("Die Spielstandsperre wurde bereits angefordert.");
    let granted!: () => void;
    let failed!: (reason: unknown) => void;
    const acquisition = new Promise<void>((resolve, reject) => {
      granted = resolve;
      failed = reject;
    });
    this.completion = navigator.locks.request(
      "mhc:writer",
      { ifAvailable: true },
      async (lock) => {
        if (!lock) {
          failed(
            new Error(
              "Das Spiel ist bereits in einem anderen Fenster geöffnet.",
            ),
          );
          return;
        }
        this.lockHeld = true;
        granted();
        // Only a saved, terminated runtime may request explicit release.
        await new Promise<void>((resolve) => {
          this.releaseLock = resolve;
        });
        this.lockHeld = false;
      },
    );
    void this.completion.catch(failed);
    await acquisition;
  }

  async assertHeld(): Promise<void> {
    if (!this.lockHeld)
      throw new Error("Der Spielstand ist nicht mehr gesperrt.");
  }

  async release(): Promise<void> {
    if (!this.lockHeld) return;
    this.lockHeld = false;
    this.releaseLock?.();
    await this.completion;
    this.releaseLock = null;
    this.completion = null;
  }
}
