import type { ActorCue } from "./ActorCue.ts";
import type { SpeechView } from "../bridge/contracts.ts";
import { AssetCatalog } from "../room/AssetCatalog.ts";
import { button, element } from "./dom.ts";
import { commandSucceeded, textPages } from "./model.ts";
import {
  bubblePosition,
  SpeechEvidence,
  SpeechPagesEvidence,
  speechEmote,
  type SpeechBounds,
} from "./SpeechPresentation.ts";

type SpeechCommand = (
  name: string,
  args: Record<string, unknown>,
) => Promise<unknown>;

/** One actor-anchored surface for authored text, original emotes and accents. */
export class SpeechBubble {
  readonly element = element("aside", "pet-bubble speech-bubble");
  private text = element("p", "bubble-text");
  private artwork = element("div", "bubble-artwork");
  private controls = element("div", "bubble-controls");
  private speech?: SpeechView;
  private enabled = true;
  private page = 0;
  private pages: string[] = [];
  private signature = "";
  private cueIdentity = "";
  private evidence = new SpeechEvidence();
  private pageEvidence = new SpeechPagesEvidence();

  constructor(
    private host: HTMLElement,
    private assets: AssetCatalog,
    private command: SpeechCommand,
    private cue?: ActorCue,
  ) {
    this.element.hidden = true;
    this.element.setAttribute("aria-live", "polite");
    this.element.setAttribute("aria-label", "Pochi sagt");
    this.element.append(this.artwork, this.text, this.controls);
    host.append(this.element);
  }

  update(
    speech: SpeechView,
    expression: string | null,
    expressionId?: number,
  ): void {
    if (this.cueIdentity !== this.cue?.identity) {
      this.cueIdentity = this.cue?.identity ?? "";
      this.evidence = new SpeechEvidence();
      this.pageEvidence = new SpeechPagesEvidence();
      this.page = 0;
    }
    if (speech.id !== this.speech?.id) this.page = 0;
    this.speech = speech;
    this.element.dataset.cue = this.cue?.identity ?? String(speech.id);
    const signature = JSON.stringify([
      speech.id,
      speech.text,
      speech.emote,
      speech.accent,
      speech.story,
      expression,
      expressionId,
      this.page,
    ]);
    if (signature === this.signature) return;
    this.signature = signature;
    this.pages =
      speech.text.length <= 180 ? [speech.text] : textPages(speech.text, 180);
    this.page = Math.min(this.page, this.pages.length - 1);
    this.text.textContent = this.pages[this.page] ?? "";
    this.text.hidden = !speech.text;
    this.artwork.replaceChildren();
    const emote = this.assets.emote(
      speechEmote(speech.emote, speech.text ? expression : null),
    );
    if (emote) this.artwork.append(emote);
    if (speech.accent)
      this.artwork.append(
        element("span", "speech-accent", String(speech.accent)),
      );
    this.artwork.hidden = !this.artwork.childElementCount;
    this.element.classList.toggle("emote-only", !speech.text);
    this.controls.replaceChildren();
    if (this.page < this.pages.length - 1) {
      const next = button(
        "Weiterlesen",
        () => {
          this.page++;
          this.signature = "";
          this.update(speech, expression, expressionId);
        },
        "cat-button nav-next",
      );
      next.dataset.pageNext = "true";
      next.disabled = !this.pageEvidence.has(speech.id, this.page);
      this.controls.append(next);
    } else if (speech.story) {
      const next = button(
        "Weiter",
        () => {
          void this.command("speech_next", { after_speech_id: speech.id });
        },
        "cat-button nav-next",
      );
      next.disabled = !this.evidence.has(speech.id);
      this.controls.append(next);
    }
    this.controls.hidden = !this.controls.childElementCount;
  }

  resetVisibility(): void {
    this.evidence.sample(-1, false, performance.now());
    if (this.speech)
      this.pageEvidence.sample(
        this.speech.id,
        this.page,
        this.pages.length,
        false,
        performance.now(),
      );
  }

  setEnabled(enabled: boolean): void {
    this.enabled = enabled;
    if (!enabled) {
      this.element.hidden = true;
      this.resetVisibility();
    }
  }

  position(bounds: SpeechBounds): void {
    const speech = this.speech;
    const hasContent = Boolean(
      speech && (speech.text || speech.emote || speech.accent),
    );
    const shown =
      this.enabled &&
      !document.hidden &&
      bounds.visible !== false &&
      hasContent &&
      (this.cue?.active(performance.now()) ?? true);
    this.element.hidden = !shown;
    if (!shown || !speech) {
      this.evidence.sample(-1, false, performance.now());
      if (speech)
        this.pageEvidence.sample(
          speech.id,
          this.page,
          this.pages.length,
          false,
          performance.now(),
        );
      return;
    }
    const rect = this.element.getBoundingClientRect();
    const position = bubblePosition(bounds, rect, {
      width: this.host.clientWidth,
      height: this.host.clientHeight,
    });
    this.element.style.left = `${position.x}px`;
    this.element.style.top = `${position.y}px`;
    this.element.style.setProperty("--tail-x", `${position.tailX}px`);
    this.element.dataset.side = position.side;
    const textVisible =
      Boolean(speech.text) &&
      rect.height <= this.host.clientHeight - 16 &&
      this.text.scrollHeight <= this.text.clientHeight &&
      this.text.scrollWidth <= this.text.clientWidth;
    const allTextShown = this.pageEvidence.sample(
      speech.id,
      this.page,
      this.pages.length,
      textVisible,
      performance.now(),
    );
    const pageNext =
      this.controls.querySelector<HTMLButtonElement>("[data-page-next]");
    if (pageNext)
      pageNext.disabled = !this.pageEvidence.has(speech.id, this.page);
    if (
      this.evidence.sample(
        speech.id,
        textVisible && allTextShown,
        performance.now(),
      )
    ) {
      void this.command("speech_ack", { id: speech.id, ...this.cue?.receipt() })
        .then((reply) => {
          const accepted = commandSucceeded(reply);
          this.evidence.complete(speech.id, accepted);
          if (accepted && this.speech?.id === speech.id)
            this.controls.querySelectorAll("button").forEach((node) => {
              node.disabled = false;
            });
        })
        .catch(() => this.evidence.complete(speech.id, false));
    }
  }
}
