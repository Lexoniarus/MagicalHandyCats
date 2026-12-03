import type { GamePresenter, GameSurface } from "./GameSurface.ts";
import { element, paragraph } from "../ui/dom.ts";
import { wording } from "../ui/model.ts";

/** RockPaperScissors projection and accessible controls. */
export class RockPaperScissorsPresenter implements GamePresenter {
  render(surface: GameSurface): void {
    const names: Record<string, string> = {
      rock: "Stein",
      paper: "Papier",
      scissors: "Schere",
    };
    surface.status.textContent = surface.data.busy
      ? "Schere … Stein … Papier …"
      : "Wähle deine Tatze.";
    const opponent = element("div", "rps-opponent");
    const cat =
      typeof surface.data.companion === "string"
        ? surface.data.companion
        : typeof surface.data.aiko === "string"
          ? surface.data.aiko
          : null;
    opponent.append(
      surface.assets.gameImage(
        surface.id,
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
      const node = surface.control(names[id] ?? id, "choose", id);
      node.prepend(surface.assets.gameImage(surface.id, id, ""));
      node.classList.toggle("chosen", surface.data.player === id);
      node.dataset.focus = `rps-${id}`;
      choices.append(node);
    }
    surface.content.append(opponent, choices);
    if (surface.data.player && !surface.data.busy) {
      surface.content.append(
        paragraph(`Du: ${names[String(surface.data.player)] ?? ""}`),
      );
      const result = wording(surface.data.result);
      if (result)
        surface.content.append(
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
