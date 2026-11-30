import { GameDraft } from "./GameDraft";
import { AssetCatalog } from "../room/AssetCatalog";
import { button, element, paragraph, type Command } from "../ui/dom";
import {
  cardAsset,
  cardLabel,
  COLOR_LABELS,
  GAME_LABELS,
  gameActionsDisabled,
  numeric,
  pageItems,
  record,
  textPages,
  values,
  wording,
  type Data,
} from "../ui/model";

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
  private listen = button("Zuhören", () => {
    this.reading = !this.reading;
    this.render();
  });
  private speech: Data = {};
  private reading = false;
  private readingPage = 0;
  private shortView = false;
  private resizeObserver: ResizeObserver;

  constructor(
    private assets: AssetCatalog,
    private command: Command,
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
  }

  destroy(): void {
    this.resizeObserver.disconnect();
  }

  updateSpeech(value: unknown): void {
    const next = record(value);
    const changed =
      next.id !== this.speech.id || next.text !== this.speech.text;
    if (next.id !== this.speech.id) this.readingPage = 0;
    this.speech = next;
    this.listen.hidden = this.sleeping || !next.active || !next.text;
    if (changed && this.reading && !this.element.hidden) this.render();
  }

  update(value: unknown, sleeping = false): void {
    this.sleeping = sleeping;
    this.sleepPause.hidden = !sleeping;
    this.element.dataset.sleeping = String(sleeping);
    this.listen.hidden = sleeping || !this.speech.active || !this.speech.text;
    if (!value) {
      this.element.hidden = true;
      this.signature = "";
      this.draft.close();
      this.reading = false;
      return;
    }
    const next = record(value);
    const id = wording(next.id);
    if (this.draft.enter(id, wording(next.episode_id))) this.reading = false;
    this.id = id;
    const signature = JSON.stringify([next, sleeping]);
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
    if (this.sleeping) return;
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
    if (this.reading) {
      const pages = textPages(wording(this.speech.text), 320);
      this.readingPage = Math.min(this.readingPage, pages.length - 1);
      this.status.textContent = "Pochi erzählt";
      this.content.append(
        paragraph(pages[this.readingPage] ?? "", "spoken-text"),
      );
      if (this.readingPage > 0)
        this.content.append(
          button("Vorherige Seite", () => {
            this.readingPage--;
            this.render();
          }),
        );
      if (this.readingPage < pages.length - 1)
        this.content.append(
          button("Weiterlesen", () => {
            this.readingPage++;
            this.render();
          }),
        );
      else {
        const acknowledge = button("Gelesen", () => {
          void this.command("speech_ack", { id: this.speech.id }).then(() => {
            this.reading = false;
            this.render();
          });
        });
        acknowledge.disabled = this.sleeping;
        this.content.append(acknowledge);
      }
      this.content.append(
        button("Zurück zum Spiel", () => {
          this.reading = false;
          this.render();
        }),
      );
      return;
    }
    if (this.data.preparing) {
      this.status.textContent = "Die Katze macht sich bereit …";
      this.content.append(paragraph("Gleich geht es los."));
      return;
    }
    switch (this.id) {
      case "tic_tac_toe":
        this.ticTacToe();
        break;
      case "connect_four":
        this.connectFour();
        break;
      case "blackjack":
        this.blackjack();
        break;
      case "mastermind":
        this.mastermind();
        break;
      case "quiz":
        this.quiz();
        break;
      case "rock_paper_scissors":
        this.rockPaperScissors();
        break;
      default:
        this.status.textContent = "Dieses Spiel ist gerade nicht verfügbar.";
    }
    if (focused)
      [...this.content.querySelectorAll<HTMLElement>("[data-focus]")]
        .find((node) => node.dataset.focus === focused)
        ?.focus({ preventScroll: true });
  }

  private pager(key: string, count: number, size: number): HTMLElement {
    const max = Math.max(0, Math.ceil(count / size) - 1);
    const page = Math.min(max, this.draft.pages.get(key) ?? 0);
    this.draft.pages.set(key, page);
    const row = element("nav", "pager");
    row.setAttribute("aria-label", "Seiten");
    const prev = button("Zurück", () => {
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
    if (visible) this.content.append(this.control("Nächste Runde", "next"));
  }

  private ticTacToe(): void {
    const board = record(this.data.board);
    const cells = values(board.cells);
    const winning = values(board.winning_line);
    const ended = board.winner !== null && board.winner !== undefined;
    this.status.textContent = ended
      ? board.winner === "X"
        ? "Du gewinnst!"
        : board.winner === "O"
          ? "Die Katze gewinnt!"
          : "Unentschieden."
      : board.turn === "X" && !this.data.busy
        ? "Du bist am Zug."
        : "Die Katze ist am Zug …";
    const grid = element("div", "ttt-board");
    grid.style.backgroundImage = `url("${this.assets.url(this.assets.gameKey(this.id, "board"))}")`;
    grid.setAttribute("role", "group");
    grid.setAttribute("aria-label", "Tic-Tac-Toe-Felder");
    for (let i = 0; i < 9; i++) {
      const mark = wording(cells[i]);
      const node = this.control("", "choose", i);
      node.dataset.focus = `ttt-${i}`;
      node.setAttribute("aria-label", `Feld ${i + 1}: ${mark || "leer"}`);
      node.disabled ||= Boolean(mark || ended || board.turn !== "X");
      node.className = `ttt-cell${winning.includes(i) ? " winning" : ""}`;
      if (winning.includes(i))
        node.style.backgroundImage = `url("${this.assets.url(this.assets.gameKey(this.id, "winning-cell"))}")`;
      if (mark)
        node.append(
          this.assets.gameImage(
            this.id,
            mark === "X" ? "mark-x" : "mark-o",
            mark,
          ),
        );
      grid.append(node);
    }
    this.content.append(grid);
    this.nextRound(ended);
  }

  private connectFour(): void {
    const board = record(this.data.board);
    const cells = values(board.cells);
    const ended = board.winner !== null && board.winner !== undefined;
    this.status.textContent = ended
      ? board.winner === 1
        ? "Du gewinnst!"
        : board.winner === 2
          ? "Die Katze gewinnt!"
          : "Das Brett ist voll: unentschieden."
      : this.data.busy || board.turn !== 1
        ? "Die Katze ist am Zug …"
        : "Wähle eine der sieben Spalten.";
    const columns = element("div", "c4-columns");
    for (let column = 0; column < 7; column++) {
      const input = this.control(String(column + 1), "choose", column);
      input.dataset.focus = `c4-${column}`;
      input.setAttribute("aria-label", `Stein in Spalte ${column + 1}`);
      const top = Array.isArray(cells[0])
        ? values(cells[0])[column]
        : cells[column];
      input.disabled ||= ended || board.turn !== 1 || Boolean(top);
      columns.append(input);
    }
    const stage = element("div", "c4-board");
    const drop = record(this.data.drop);
    const movingCell =
      typeof drop.cell === "number" && numeric(drop.fraction, -1) >= 0
        ? drop.cell
        : -1;
    stage.append(this.assets.gameImage(this.id, "board-back", "", "c4-layer"));
    for (let row = 0; row < 6; row++)
      for (let column = 0; column < 7; column++) {
        const mark = Array.isArray(cells[row])
          ? values(cells[row])[column]
          : cells[row * 7 + column];
        if (!mark || row * 7 + column === movingCell) continue;
        const disc = this.assets.gameImage(
          this.id,
          Number(mark) === 1 ? "disc-player" : "disc-cat",
          `${Number(mark) === 1 ? "Dein Stein" : "Katzenstein"}, Zeile ${row + 1}, Spalte ${column + 1}`,
          "c4-disc",
        );
        disc.style.left = `${column * 44 + 2}px`;
        disc.style.top = `${row * 44 + 2}px`;
        const winning = values(board.winning_cells ?? board.winning_line).some(
          (cell) =>
            Array.isArray(cell)
              ? cell[0] === row && cell[1] === column
              : cell === row * 7 + column,
        );
        if (winning) {
          const ring = this.assets.gameImage(
            this.id,
            "winning-ring",
            "",
            "c4-ring",
          );
          ring.style.left = `${column * 44}px`;
          ring.style.top = `${row * 44}px`;
          stage.append(ring);
        }
        stage.append(disc);
      }
    if (movingCell >= 0) {
      const row = Math.floor(movingCell / 7),
        column = movingCell % 7;
      const disc = this.assets.gameImage(
        this.id,
        drop.player === 1 ? "disc-player" : "disc-cat",
        "Fallender Stein",
        "c4-disc",
      );
      disc.style.left = `${column * 44 + 2}px`;
      disc.style.top = `${row * 44 + 2}px`;
      stage.append(disc);
      if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
        const fraction = Math.max(0, Math.min(1, numeric(drop.fraction)));
        disc.animate(
          [
            { transform: `translateY(${-(row * 44 + 42) * (1 - fraction)}px)` },
            { transform: "translateY(0)" },
          ],
          { duration: Math.max(1, (1 - fraction) * 180), fill: "forwards" },
        );
      }
    }
    stage.append(
      this.assets.gameImage(this.id, "board-front", "", "c4-layer front"),
    );
    const viewport = element("div", "c4-viewport");
    viewport.append(stage);
    this.content.append(columns, viewport);
    this.nextRound(ended);
  }

  private blackjack(): void {
    const table = record(this.data.table);
    const dealerHand = record(this.data.hand);
    const allowed = table.phase === "player" && !this.data.busy;
    const result = wording(table.result);
    this.status.textContent = result
      ? result === "win"
        ? "Du gewinnst!"
        : result === "loss"
          ? "Die Katze gewinnt."
          : "Unentschieden."
      : allowed
        ? "Noch eine Karte oder halten?"
        : "Die Karten werden gegeben …";
    if (this.shortView) {
      const switcher = element("div", "action-row");
      for (const [key, label] of [
        [0, "Katzenkarten"],
        [1, "Deine Karten"],
      ] as const) {
        switcher.append(
          button(label, () => {
            this.draft.pages.set("bj-hand", key);
            this.render();
          }),
        );
      }
      this.content.append(switcher);
    }
    const hands = [
      [
        "Katze",
        "dealer",
        values(dealerHand.cards ?? table.dealer),
        table.dealer_total,
      ],
      ["Du", "player", values(table.player), table.player_total],
    ] as [string, string, unknown[], unknown][];
    for (const [index, [label, key, cards, total]] of hands.entries()) {
      if (this.shortView && index !== (this.draft.pages.get("bj-hand") ?? 1))
        continue;
      const group = element("section", "bj-hand");
      group.append(
        element(
          "h3",
          "",
          `${label}${typeof total === "number" ? ` · ${total} Punkte` : ""}`,
        ),
      );
      const row = element("div", "bj-cards");
      for (const card of pageItems(cards, this.draft.pages.get(key) ?? 0, 2)) {
        row.append(
          this.assets.image(cardAsset(card), cardLabel(card), "bj-card"),
        );
      }
      group.append(row, this.pager(key, cards.length, 2));
      this.content.append(group);
    }
    const actions = element("div", "action-row");
    const hit = this.control("Karte", "hit");
    const stand = this.control("Halten", "stand");
    hit.disabled ||= !allowed;
    stand.disabled ||= !allowed;
    actions.append(hit, stand);
    this.content.append(actions);
    this.nextRound(Boolean(result));
  }

  private mastermind(): void {
    const view = record(this.data.view);
    const guesses = values(view.guesses);
    if (guesses.length !== this.draft.guessCount) {
      this.draft.guessCount = guesses.length;
      this.draft.selected = [null, null, null, null];
      this.draft.activeSlot = 0;
      this.draft.pages.set(
        "history",
        Math.floor(Math.max(0, guesses.length - 1) / 2),
      );
    }
    const editable =
      !gameActionsDisabled(this.data, this.sleeping) && !view.result;
    const historyOnly =
      this.shortView && this.draft.pages.get("history-view") === 1;
    this.status.textContent = view.result
      ? view.result === "win"
        ? "Code geknackt!"
        : "Diesmal gewinnt die Katze."
      : this.data.busy
        ? "Die Katze prüft …"
        : `Versuch ${guesses.length + 1} von 10`;
    const secret = element("div", "mm-secret");
    secret.append(element("span", "", "Katzen-Code:"));
    for (const color of values(record(this.data.code).slots)) {
      if (typeof color === "string")
        secret.append(
          this.assets.gameImage(
            this.id,
            `peg-${color}`,
            COLOR_LABELS[color],
            "mm-piece",
          ),
        );
      else secret.append(element("span", "mm-hidden", "?"));
    }
    this.content.append(secret);
    const slots = element("div", "mm-slots");
    this.draft.selected.forEach((color, index) => {
      const node = button(
        "",
        () => {
          this.draft.activeSlot = index;
          if (this.draft.selectedColor)
            this.draft.selected[index] = this.draft.selectedColor;
          this.render();
        },
        `mm-slot${this.draft.activeSlot === index ? " selected" : ""}`,
      );
      node.disabled = !editable;
      node.dataset.focus = `mm-${index}`;
      node.setAttribute(
        "aria-label",
        `Position ${index + 1}: ${color ? COLOR_LABELS[color] : "leer"}`,
      );
      node.append(
        this.assets.gameImage(
          this.id,
          color ? `peg-${color}` : "empty-socket",
          "",
          "mm-piece",
        ),
      );
      slots.append(node);
    });
    if (!view.result && !historyOnly) {
      this.content.append(slots);
      const palette = element("div", "mm-palette");
      for (const color of values(this.data.colors).map(String)) {
        const node = button(COLOR_LABELS[color] ?? color, () => {
          this.draft.selectedColor = color;
          this.draft.selected[this.draft.activeSlot] = color;
          this.draft.activeSlot = (this.draft.activeSlot + 1) % 4;
          this.render();
        });
        node.disabled = !editable;
        node.dataset.focus = `color-${color}`;
        node.append(
          this.assets.gameImage(this.id, `peg-${color}`, "", "mm-color"),
        );
        palette.append(node);
      }
      const submit = this.control("Prüfen", "submit", [...this.draft.selected]);
      submit.disabled ||=
        !editable || this.draft.selected.some((value) => value === null);
      const clear = button("Position leeren", () => {
        this.draft.selected[this.draft.activeSlot] = null;
        this.render();
      });
      clear.disabled = !editable;
      const actions = element("div", "action-row");
      actions.append(submit, clear);
      this.content.append(palette, actions);
    }
    const history = element("section", "mm-history");
    for (const raw of pageItems(
      guesses,
      this.draft.pages.get("history") ?? 0,
      2,
    )) {
      const index = guesses.indexOf(raw);
      const guess = record(raw);
      const row = element("div", "mm-guess");
      row.append(element("span", "", `${index + 1}.`));
      for (const color of values(guess.colors))
        row.append(
          this.assets.gameImage(
            this.id,
            `peg-${String(color)}`,
            COLOR_LABELS[String(color)],
            "mm-history-piece",
          ),
        );
      const feedback = record(guess.feedback);
      const count =
        index === guesses.length - 1 ? numeric(this.data.feedback_count, 4) : 4;
      const exact = Math.min(numeric(feedback.exact), count);
      const misplaced = Math.max(
        0,
        Math.min(numeric(feedback.misplaced), count - exact),
      );
      const result = element("span", "mm-feedback");
      for (let i = 0; i < exact; i++)
        result.append(
          this.assets.gameImage(
            this.id,
            "feedback-exact",
            "",
            "mm-feedback-piece",
          ),
        );
      for (let i = 0; i < misplaced; i++)
        result.append(
          this.assets.gameImage(
            this.id,
            "feedback-misplaced",
            "",
            "mm-feedback-piece",
          ),
        );
      result.append(
        element("small", "", `${exact} exakt · ${misplaced} versetzt`),
      );
      row.append(result);
      history.append(row);
    }
    if (!this.shortView || view.result || historyOnly) {
      this.content.append(history, this.pager("history", guesses.length, 2));
    }
    if (this.shortView && !view.result && guesses.length)
      this.content.append(
        button(
          historyOnly ? "Zurück zur Eingabe" : "Bisherige Versuche",
          () => {
            this.draft.pages.set("history-view", historyOnly ? 0 : 1);
            this.render();
          },
        ),
      );
    this.nextRound(Boolean(view.result));
  }

  private quiz(): void {
    this.score.textContent = `Frage ${numeric(this.data.index) + 1} von 10 · ${numeric(this.data.score)} richtig`;
    const questions = textPages(wording(this.data.question), 90);
    const qPage = Math.min(
      questions.length - 1,
      this.draft.pages.get("question") ?? 0,
    );
    const question = element("div", "quiz-question");
    question.style.backgroundImage = `url("${this.assets.url(this.assets.gameKey(this.id, "question-header"))}")`;
    question.append(element("h3", "", questions[qPage]));
    this.content.append(question, this.pager("question", questions.length, 1));
    const answers = values(this.data.answers);
    const size = answers.some((a) => wording(record(a).text).length > 75)
      ? 2
      : 4;
    const choices = element("div", "quiz-answers");
    for (const raw of pageItems(
      answers,
      this.draft.pages.get("answers") ?? 0,
      size,
    )) {
      const answer = record(raw);
      const node = this.control(wording(answer.text), "answer", answer.id);
      node.disabled ||=
        this.data.selected !== null && this.data.selected !== undefined;
      if (this.data.selected === answer.id) node.classList.add("chosen");
      if (this.data.revealed && this.data.correct === answer.id)
        node.classList.add("correct");
      const motif =
        this.data.revealed && this.data.correct === answer.id
          ? "result-correct"
          : this.data.revealed && this.data.selected === answer.id
            ? "result-incorrect"
            : this.data.selected === answer.id
              ? "answer-selected"
              : "answer-neutral";
      node.prepend(
        this.assets.gameImage(this.id, motif, "", "quiz-answer-motif"),
      );
      choices.append(node);
    }
    this.content.append(choices, this.pager("answers", answers.length, size));
    const explanation = wording(this.data.explanation);
    if (this.data.revealed && explanation) {
      const pages = textPages(explanation, 150);
      const index = Math.min(
        pages.length - 1,
        this.draft.pages.get("explanation") ?? 0,
      );
      this.content.append(
        paragraph(pages[index] ?? "", "quiz-explanation"),
        this.pager("explanation", pages.length, 1),
      );
    }
    if (this.data.revealed && this.data.finished)
      this.content.append(
        this.assets.gameImage(
          this.id,
          "round-complete",
          "Fragerunde beendet",
          "quiz-completion",
        ),
      );
    if (this.data.revealed)
      this.content.append(
        this.control(this.data.finished ? "Neue Fragerunde" : "Weiter", "next"),
      );
    this.status.textContent = this.data.busy
      ? "Die Katze überlegt …"
      : this.data.revealed
        ? this.data.correct === this.data.selected
          ? "Richtig!"
          : "Diesmal nicht ganz."
        : "Welche Antwort stimmt?";
  }

  private rockPaperScissors(): void {
    const names: Record<string, string> = {
      rock: "Stein",
      paper: "Papier",
      scissors: "Schere",
    };
    this.status.textContent = this.data.busy
      ? "Schere … Stein … Papier …"
      : "Wähle deine Tatze.";
    const opponent = element("div", "rps-opponent");
    const cat =
      typeof this.data.companion === "string"
        ? this.data.companion
        : typeof this.data.aiko === "string"
          ? this.data.aiko
          : null;
    opponent.append(
      this.assets.gameImage(
        this.id,
        cat ?? "concealed-back",
        cat ? names[cat] : "Verdeckte Katzenwahl",
      ),
    );
    opponent.append(
      paragraph(
        cat ? `Katze: ${names[cat]}` : "Die Katzenwahl bleibt verdeckt.",
      ),
    );
    const choices = element("div", "rps-choices");
    for (const id of ["rock", "paper", "scissors"]) {
      const node = this.control(names[id] ?? id, "choose", id);
      node.prepend(this.assets.gameImage(this.id, id, ""));
      node.classList.toggle("chosen", this.data.player === id);
      node.dataset.focus = `rps-${id}`;
      choices.append(node);
    }
    this.content.append(opponent, choices);
    if (this.data.player && !this.data.busy) {
      this.content.append(
        paragraph(`Du: ${names[String(this.data.player)] ?? ""}`),
      );
      const result = wording(this.data.result);
      if (result)
        this.content.append(
          paragraph(
            result === "win"
              ? "Du gewinnst!"
              : result === "loss"
                ? "Die Katze gewinnt!"
                : "Unentschieden.",
          ),
        );
    }
  }
}
