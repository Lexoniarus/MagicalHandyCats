import { GAME_CONTROLS } from "./GameCopy.ts";
import type { GamePresenter, GameSurface } from "./GameSurface.ts";
import { button, element } from "../ui/dom.ts";
import {
  COLOR_LABELS,
  gameActionsDisabled,
  numeric,
  pageItems,
  record,
  values,
} from "../ui/model.ts";

/** Mastermind projection and accessible controls. */
export class MastermindPresenter implements GamePresenter {
  render(surface: GameSurface): void {
    const view = record(surface.data.view);
    const guesses = values(view.guesses);
    if (guesses.length !== surface.draft.guessCount) {
      surface.draft.guessCount = guesses.length;
      surface.draft.selected = [null, null, null, null];
      surface.draft.activeSlot = 0;
      surface.draft.pages.set(
        "history",
        Math.floor(Math.max(0, guesses.length - 1) / 2),
      );
    }
    const editable =
      !gameActionsDisabled(surface.data, surface.sleeping) && !view.result;
    const historyOnly =
      surface.shortView && surface.draft.pages.get("history-view") === 1;
    surface.status.textContent = view.result
      ? view.result === "win"
        ? "Code geknackt!"
        : "Diesmal gewinnt die Katze."
      : surface.data.busy
        ? "Die Katze prüft …"
        : `Versuch ${guesses.length + 1} von 10`;
    const secret = element("div", "mm-secret");
    secret.append(element("span", "", "Katzen-Code:"));
    for (const color of values(record(surface.data.code).slots)) {
      if (typeof color === "string")
        secret.append(
          surface.assets.gameImage(
            surface.id,
            `peg-${color}`,
            COLOR_LABELS[color],
            "mm-piece",
          ),
        );
      else secret.append(element("span", "mm-hidden", "?"));
    }
    surface.content.append(secret);
    const slots = element("div", "mm-slots");
    surface.draft.selected.forEach((color, index) => {
      const node = button(
        "",
        () => {
          surface.draft.activeSlot = index;
          if (surface.draft.selectedColor)
            surface.draft.selected[index] = surface.draft.selectedColor;
          surface.render();
        },
        `mm-slot${surface.draft.activeSlot === index ? " selected" : ""}`,
      );
      node.disabled = !editable;
      node.dataset.focus = `mm-${index}`;
      node.setAttribute(
        "aria-label",
        `Position ${index + 1}: ${color ? COLOR_LABELS[color] : "leer"}`,
      );
      node.append(
        surface.assets.gameImage(
          surface.id,
          color ? `peg-${color}` : "empty-socket",
          "",
          "mm-piece",
        ),
      );
      slots.append(node);
    });
    if (!view.result && !historyOnly) {
      surface.content.append(slots);
      const palette = element("div", "mm-palette");
      for (const color of values(surface.data.colors).map(String)) {
        const node = button(COLOR_LABELS[color] ?? color, () => {
          surface.draft.selectedColor = color;
          surface.draft.selected[surface.draft.activeSlot] = color;
          surface.draft.activeSlot = (surface.draft.activeSlot + 1) % 4;
          surface.render();
        });
        node.disabled = !editable;
        node.dataset.focus = `color-${color}`;
        node.append(
          surface.assets.gameImage(surface.id, `peg-${color}`, "", "mm-color"),
        );
        palette.append(node);
      }
      const submit = surface.control(GAME_CONTROLS.submit, "submit", [
        ...surface.draft.selected,
      ]);
      submit.disabled ||=
        !editable || surface.draft.selected.some((value) => value === null);
      const clear = button("Position leeren", () => {
        surface.draft.selected[surface.draft.activeSlot] = null;
        surface.render();
      });
      clear.disabled = !editable;
      const actions = element("div", "action-row");
      actions.append(submit, clear);
      surface.content.append(palette, actions);
    }
    const history = element("section", "mm-history");
    for (const raw of pageItems(
      guesses,
      surface.draft.pages.get("history") ?? 0,
      2,
    )) {
      const index = guesses.indexOf(raw);
      const guess = record(raw);
      const row = element("div", "mm-guess");
      row.append(element("span", "", `${index + 1}.`));
      for (const color of values(guess.colors))
        row.append(
          surface.assets.gameImage(
            surface.id,
            `peg-${String(color)}`,
            COLOR_LABELS[String(color)],
            "mm-history-piece",
          ),
        );
      const feedback = record(guess.feedback);
      const count =
        index === guesses.length - 1
          ? numeric(surface.data.feedback_count, 4)
          : 4;
      const exact = Math.min(numeric(feedback.exact), count);
      const misplaced = Math.max(
        0,
        Math.min(numeric(feedback.misplaced), count - exact),
      );
      const result = element("span", "mm-feedback");
      for (let i = 0; i < exact; i++)
        result.append(
          surface.assets.gameImage(
            surface.id,
            "feedback-exact",
            "",
            "mm-feedback-piece",
          ),
        );
      for (let i = 0; i < misplaced; i++)
        result.append(
          surface.assets.gameImage(
            surface.id,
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
    if (!surface.shortView || view.result || historyOnly) {
      surface.content.append(
        history,
        surface.pager("history", guesses.length, 2),
      );
    }
    if (surface.shortView && !view.result && guesses.length)
      surface.content.append(
        button(
          historyOnly ? "Zurück zur Eingabe" : "Bisherige Versuche",
          () => {
            surface.draft.pages.set("history-view", historyOnly ? 0 : 1);
            surface.render();
          },
        ),
      );
    surface.nextRound(Boolean(view.result));
  }
}
