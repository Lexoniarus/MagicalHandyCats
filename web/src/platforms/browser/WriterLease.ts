/** A document-lifetime lock fences workers, including long flushes and suspension. */
export class WriterLease {
  private lockHeld = false;

  async acquire(): Promise<void> {
    // Expiring leases cannot safely fence a suspended writer during an IDBFS flush.
    if (!navigator.locks) throw new Error(
      'Dieser Browser unterstützt keine sichere Spielstandsperre. Bitte aktualisiere deinen Browser.');
    await new Promise<void>((resolve, reject) => {
      void navigator.locks.request('mhc:writer', {ifAvailable: true}, async lock => {
        if (!lock) {
          reject(new Error('Das Spiel ist bereits in einem anderen Fenster geöffnet.'));
          return;
        }
        this.lockHeld = true;
        resolve();
        // The browser releases this lock only when the owning document is destroyed.
        await new Promise<void>(() => undefined);
      }).catch(reject);
    });
  }

  async assertHeld(): Promise<void> {
    if (!this.lockHeld) throw new Error('Der Spielstand ist nicht mehr gesperrt.');
  }
}
