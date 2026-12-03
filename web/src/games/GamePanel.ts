import { GAME_CONTROLS } from "./GameCopy.ts";
import type { ActorCue } from "../ui/ActorCue.ts";
import { RockPaperScissorsPresenter } from "./RockPaperScissorsPresenter.ts";
import { QuizPresenter } from "./QuizPresenter.ts";
import { MastermindPresenter } from "./MastermindPresenter.ts";
import { BlackjackPresenter } from "./BlackjackPresenter.ts";
import { ConnectFourPresenter } from "./ConnectFourPresenter.ts";
import { TicTacToePresenter } from "./TicTacToePresenter.ts";
import { GameDraft } from "./GameDraft.ts";
import {
  SpeechEvidence,
  SpeechPagesEvidence,
  speechEmote,
} from "../ui/SpeechPresentation.ts";
import { AssetCatalog } from "../room/AssetCatalog.ts";
import { button, element, paragraph, type Command } from "../ui/dom.ts";
import {
  GAME_LABELS,
  commandSucceeded,
  gameActionsDisabled,
  gameViewSignature,
  numeric,
  record,
  textPages,
  values,
  wording,
  type Data,
} from "../ui/model.ts";

/** The backend owns every turn, deadline, hidden value and result. */
export class GamePanel {
  readonly element = element("section", "game-panel");
  private content = element("div", "game-body");
  private title = element("h2");
  private status = paragraph("", "game-state");
  private score = paragraph("", "game-score");
  private data: Data = {};
  private id = "";
  private signature = "";
  private sleeping = false;
  private sleepPause = element("div", "game-pause");
  private readonly draft = new GameDraft();
  private listen = button(GAME_CONTROLS.listen, () => {
    this.comment.focus({ preventScroll: true });
  });
  private speech: Data = {};
  private shortView = false;
  private resizeObserver: ResizeObserver;
  private careActive = false;
  private readiness: Data = {};
  private comment = element("div", "game-comment");
  private expression: string | null = null;
  private cueIdentity = "";
  private speechEvidence = new SpeechEvidence();
  private pageEvidence = new SpeechPagesEvidence();
  private commentPage = 0;
  private commentPages: string[] = [];
  private expressionId?: number;
  private frame = 0;

  constructor(
    private assets: AssetCatalog,
    private command: Command,
    private onCare: () => void,
    private cue?: ActorCue,
  ) {
    this.element.hidden = true;
    this.element.setAttribute("role", "dialog");
    this.element.setAttribute("aria-modal", "true");
    this.element.setAttribute("aria-label", "Gemeinsam spielen");
    const header = element("header", "panel-header");
    const close = button("Beenden", () => {
      void command("game_close", { episode_id: this.data.episode_id });
    });
    this.listen.hidden = true;
    header.append(this.title, this.listen, close);
    this.status.setAttribute("aria-live", "polite");
    this.comment.tabIndex = -1;
    this.comment.setAttribute("aria-label", "Pochi erzählt");
    this.sleepPause.hidden = true;
    this.sleepPause.append(
      paragraph("Pochi schläft. Die Partie pausiert."),
      button("Pochi aufwecken", () => {
        void this.command("game_wake", { episode_id: this.data.episode_id });
      }),
    );
    this.element.append(
      header,
      this.sleepPause,
      this.score,
      this.status,
      this.comment,
      this.content,
    );
    this.resizeObserver = new ResizeObserver(() => {
      const short = this.element.clientHeight < 620;
      if (short !== this.shortView) {
        this.shortView = short;
        if (!this.element.hidden) this.render();
      }
    });
    this.resizeObserver.observe(this.element);
    this.frame = requestAnimationFrame(this.paintSpeech);
  }

  destroy(): void {
    this.resizeObserver.disconnect();
    cancelAnimationFrame(this.frame);
  }

  resetSpeechVisibility(): void {
    this.speechEvidence.sample(-1, false, performance.now());
    this.pageEvidence.sample(
      numeric(this.speech.id),
      this.commentPage,
      this.commentPages.length,
      false,
      performance.now(),
    );
  }

  returnFromCare(): void {
    if (!this.careActive) return;
    this.careActive = false;
    this.element.hidden = !this.id;
    if (this.id) this.render();
  }

  get caring(): boolean {
    return this.careActive;
  }

  private renderComment(): void {
    this.comment.replaceChildren();
    const emote = this.assets.emote(
      speechEmote(this.speech.emote, this.speech.text ? this.expression : null),
    );
    if (emote) this.comment.append(emote);
    const text = wording(this.speech.text);
    this.commentPages = text.length <= 125 ? [text] : textPages(text, 125);
    this.commentPage = Math.min(this.commentPage, this.commentPages.length - 1);
    if (text)
      this.comment.append(paragraph(this.commentPages[this.commentPage] ?? ""));
    if (this.speech.accent)
      this.comment.append(
        element("span", "speech-accent", wording(this.speech.accent)),
      );
    if (this.commentPage < this.commentPages.length - 1) {
      const next = button(
        "Weiterlesen",
        () => {
          this.commentPage++;
          this.renderComment();
        },
        "cat-button nav-next",
      );
      next.dataset.pageNext = "true";
      next.disabled = !this.pageEvidence.has(
        numeric(this.speech.id),
        this.commentPage,
      );
      this.comment.append(next);
    } else if (this.speech.story) {
      const next = button(
        "Weiter",
        () => {
          void this.command("speech_next", {
            after_speech_id: this.speech.id,
          });
        },
        "cat-button nav-next",
      );
      next.dataset.storyNext = "true";
      next.disabled = !this.speechEvidence.has(numeric(this.speech.id));
      this.comment.append(next);
    }
    this.comment.hidden = !this.comment.childElementCount;
  }

  private paintSpeech = (): void => {
    if (this.cue && !this.cue.active(performance.now()))
      this.comment.hidden = true;
    const rect = this.comment.getBoundingClientRect();
    const panel = this.element.getBoundingClientRect();
    const text = this.comment.querySelector("p");
    const shown =
      !document.hidden &&
      !this.element.hidden &&
      !this.comment.hidden &&
      Boolean(this.speech.text) &&
      rect.height > 0 &&
      rect.top >= panel.top &&
      rect.bottom <= panel.bottom &&
      rect.top >= 0 &&
      rect.bottom <= window.innerHeight &&
      Boolean(
        text &&
        text.scrollHeight <= text.clientHeight &&
        text.scrollWidth <= text.clientWidth,
      );
    const id = numeric(this.speech.id, -1);
    const complete = this.pageEvidence.sample(
      id,
      this.commentPage,
      this.commentPages.length,
      shown,
      performance.now(),
    );
    const pageNext =
      this.comment.querySelector<HTMLButtonElement>("[data-page-next]");
    if (pageNext)
      pageNext.disabled = !this.pageEvidence.has(id, this.commentPage);
    if (this.speechEvidence.sample(id, shown && complete, performance.now())) {
      void this.command("speech_ack", { id, ...this.cue?.receipt() })
        .then((reply) => {
          const accepted = commandSucceeded(reply);
          this.speechEvidence.complete(id, accepted);
          const next =
            this.comment.querySelector<HTMLButtonElement>("[data-story-next]");
          if (accepted && id === this.speech.id && next) next.disabled = false;
        })
        .catch(() => this.speechEvidence.complete(id, false));
    }
    this.frame = requestAnimationFrame(this.paintSpeech);
  };

  updateSpeech(
    value: unknown,
    expression: string | null = null,
    expressionId?: number,
  ): void {
    const next = record(value);
    const scopeChanged = this.cue?.identity !== this.cueIdentity;
    if (scopeChanged) {
      this.cueIdentity = this.cue?.identity ?? "";
      this.speechEvidence = new SpeechEvidence();
      this.pageEvidence = new SpeechPagesEvidence();
      this.commentPage = 0;
    }
    const changed =
      scopeChanged ||
      next.id !== this.speech.id ||
      next.text !== this.speech.text ||
      next.emote !== this.speech.emote ||
      expression !== this.expression ||
      expressionId !== this.expressionId ||
      next.accent !== this.speech.accent;
    if (next.id !== this.speech.id) {
      this.commentPage = 0;
    }
    this.speech = next;
    this.expression = expression;
    this.expressionId = expressionId;
    this.listen.hidden = this.sleeping || !next.text;
    if (changed) this.renderComment();
  }

  update(value: unknown, sleeping = false, readiness?: unknown): void {
    this.readiness = record(readiness);
    this.sleeping = sleeping;
    this.sleepPause.hidden = !sleeping;
    this.element.dataset.sleeping = String(sleeping);
    this.listen.hidden = sleeping || !this.speech.text;
    if (!value) {
      this.element.hidden = true;
      this.signature = "";
      this.draft.close();
      this.careActive = false;
      this.id = "";
      return;
    }
    const next = record(value);
    if (!next.care_pause) this.careActive = false;
    if (this.careActive) {
      this.element.hidden = true;
      return;
    }
    const id = wording(next.id);
    this.draft.enter(id, wording(next.episode_id));
    this.id = id;
    const signature = gameViewSignature(next, sleeping, readiness);
    if (signature === this.signature && !this.element.hidden) return;
    this.data = next;
    this.signature = signature;
    const opening = this.element.hidden;
    this.element.hidden = false;
    this.render();
    if (opening)
      this.element
        .querySelector<HTMLButtonElement>("button")
        ?.focus({ preventScroll: true });
  }

  private action(action: string, value?: unknown): void {
    if (this.sleeping || this.data.care_pause) return;
    const args: Data = { action };
    if (this.data.episode_id !== undefined)
      args.episode_id = this.data.episode_id;
    if (value !== undefined) args.value = value;
    void this.command("game_action", args);
  }

  private control(
    label: string,
    action: string,
    value?: unknown,
  ): HTMLButtonElement {
    const node = button(label, () => this.action(action, value));
    node.disabled = gameActionsDisabled(this.data, this.sleeping);
    return node;
  }

  private render(): void {
    const focused =
      document.activeElement instanceof HTMLElement
        ? document.activeElement.dataset.focus
        : undefined;
    this.title.textContent = GAME_LABELS[this.id] ?? "Spielen";
    if (this.id === "quiz")
      this.title.prepend(this.assets.gameImage("quiz", "question-emblem", ""));
    this.element.dataset.game = this.id;
    const score = record(this.data.score);
    this.score.textContent = Object.keys(score).length
      ? `Du ${numeric(score.wins)} · Katze ${numeric(score.losses)} · Unentschieden ${numeric(score.draws)}`
      : "";
    this.content.replaceChildren();
    if (this.data.care_pause) {
      this.status.textContent = "Die Partie wartet auf Pochi.";
      const pause = element("div", "game-care-pause");
      pause.append(
        paragraph(
          "Deine Partie bleibt gespeichert. Versorge Pochi und setzt danach hier fort.",
        ),
      );
      for (const reason of values(this.readiness.reasons))
        pause.append(paragraph(wording(record(reason).text)));
      pause.append(
        button("Pochi versorgen", () => {
          this.careActive = true;
          this.element.hidden = true;
          this.onCare();
        }),
      );
      const resume = button("Partie fortsetzen", () => {
        void this.command("game_resume", {});
      });
      resume.disabled = this.sleeping || this.readiness.ready === false;
      pause.append(resume);
      this.content.append(pause);
      return;
    }
    if (this.data.preparing) {
      this.status.textContent = "Die Katze macht sich bereit …";
      this.content.append(paragraph("Gleich geht es los."));
      return;
    }
    switch (this.id) {
      case "tic_tac_toe":
        new TicTacToePresenter().render(this.surface());
        break;
      case "connect_four":
        new ConnectFourPresenter().render(this.surface());
        break;
      case "blackjack":
        new BlackjackPresenter().render(this.surface());
        break;
      case "mastermind":
        new MastermindPresenter().render(this.surface());
        break;
      case "quiz":
        new QuizPresenter().render(this.surface());
        break;
      case "rock_paper_scissors":
        new RockPaperScissorsPresenter().render(this.surface());
        break;
      default:
        this.status.textContent = "Dieses Spiel ist gerade nicht verfügbar.";
    }
    if (focused)
      [...this.content.querySelectorAll<HTMLElement>("[data-focus]")]
        .find((node) => node.dataset.focus === focused)
        ?.focus({ preventScroll: true });
  }

  private surface(): import("./GameSurface.ts").GameSurface {
    return {
      assets: this.assets,
      data: this.data,
      id: this.id,
      sleeping: this.sleeping,
      shortView: this.shortView,
      draft: this.draft,
      content: this.content,
      status: this.status,
      score: this.score,
      control: (label, action, value) => this.control(label, action, value),
      pager: (key, count, size) => this.pager(key, count, size),
      nextRound: (visible) => this.nextRound(visible),
      render: () => this.render(),
    };
  }

  private pager(key: string, count: number, size: number): HTMLElement {
    const max = Math.max(0, Math.ceil(count / size) - 1);
    const page = Math.min(max, this.draft.pages.get(key) ?? 0);
    this.draft.pages.set(key, page);
    const row = element("nav", "pager");
    row.setAttribute("aria-label", "Seiten");
    const prev = button(GAME_CONTROLS.back, () => {
      this.draft.pages.set(key, page - 1);
      this.render();
    });
    const next = button("Weiter", () => {
      this.draft.pages.set(key, page + 1);
      this.render();
    });
    prev.disabled = page <= 0;
    next.disabled = page >= max;
    row.append(prev, element("span", "", `${page + 1} / ${max + 1}`), next);
    row.hidden = count <= size;
    return row;
  }

  private nextRound(visible: boolean): void {
    if (visible)
      this.content.append(this.control(GAME_CONTROLS.nextRound, "next"));
  }
}
