/** Nonpersistent UI selection; a new authoritative episode always starts fresh. */
export class GameDraft {
  readonly pages = new Map<string, number>();
  selected: (string | null)[] = [null, null, null, null];
  activeSlot = 0;
  selectedColor: string | null = null;
  guessCount = 0;
  private identity = "";

  enter(game: string, episode: string): boolean {
    const identity = JSON.stringify([game, episode]);
    if (identity === this.identity) return false;
    this.clear();
    this.identity = identity;
    return true;
  }

  close(): void {
    this.identity = "";
    this.clear();
  }

  private clear(): void {
    this.pages.clear();
    this.selected = [null, null, null, null];
    this.activeSlot = 0;
    this.selectedColor = null;
    this.guessCount = 0;
  }
}
