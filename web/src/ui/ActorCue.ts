import type {
  CatView,
  PresentationCue,
  SpeechView,
} from "../bridge/contracts.ts";

/** A bounded actor episode, shared by room speech and game commentary. */
export class ActorCue {
  private key = "";
  private since = 0;
  private expires = Infinity;
  private cue: PresentationCue | null = null;
  private speech?: SpeechView;

  update(view: CatView, now: number): void {
    const supplied = view.presentation.cue;
    const cue =
      supplied &&
      supplied.actor_id === view.actor_id &&
      supplied.generation === view.presentation.generation
        ? supplied
        : null;
    const key = `${view.actor_id ?? "legacy"}:${view.presentation.generation ?? "legacy"}:${cue?.id ?? view.speech.id}`;
    if (key !== this.key) {
      this.key = key;
      this.since = now;
      this.expires = Infinity;
    }
    this.cue = cue;
    this.speech =
      supplied !== undefined && !cue
        ? {
            ...view.speech,
            text: "",
            emote: "",
            accent: "",
            active: false,
            story: false,
          }
        : cue
          ? { ...view.speech, text: cue.text, emote: cue.emote }
          : view.speech;
    this.expires = this.speech.text
      ? Infinity
      : Math.min(
          this.expires,
          cue
            ? now + Math.max(0, cue.duration - cue.elapsed) * 1000
            : this.since + 3000,
        );
  }

  get identity(): string {
    return this.key;
  }
  get value(): SpeechView | undefined {
    return this.speech;
  }
  active(now: number): boolean {
    return (
      Boolean(
        this.speech &&
        (this.speech.text || this.speech.emote || this.speech.accent),
      ) && now < this.expires
    );
  }
  receipt(): Record<string, string> {
    return this.cue
      ? {
          cue_id: this.cue.id,
          actor_id: this.cue.actor_id,
          generation: this.cue.generation,
        }
      : {};
  }
}
