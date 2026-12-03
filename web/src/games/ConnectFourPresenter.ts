import type { GamePresenter, GameSurface } from "./GameSurface.ts";
import { element } from "../ui/dom.ts";
import { numeric, record, values } from "../ui/model.ts";

/** ConnectFour projection and accessible controls. */
export class ConnectFourPresenter implements GamePresenter {
  render(surface: GameSurface): void {
    const board = record(surface.data.board);
    const cells = values(board.cells);
    const ended = board.winner !== null && board.winner !== undefined;
    surface.status.textContent = ended
      ? board.winner === 1
        ? "Du gewinnst!"
        : board.winner === 2
          ? "Die Katze gewinnt!"
          : "Das Brett ist voll: unentschieden."
      : surface.data.busy || board.turn !== 1
        ? "Die Katze ist am Zug …"
        : "Wähle eine der sieben Spalten.";
    const columns = element("div", "c4-columns");
    for (let column = 0; column < 7; column++) {
      const input = surface.control(String(column + 1), "choose", column);
      input.dataset.focus = `c4-${column}`;
      input.setAttribute("aria-label", `Stein in Spalte ${column + 1}`);
      const top = Array.isArray(cells[0])
        ? values(cells[0])[column]
        : cells[column];
      input.disabled ||= ended || board.turn !== 1 || Boolean(top);
      columns.append(input);
    }
    const stage = element("div", "c4-board");
    const drop = record(surface.data.drop);
    const movingCell =
      typeof drop.cell === "number" && numeric(drop.fraction, -1) >= 0
        ? drop.cell
        : -1;
    stage.append(
      surface.assets.gameImage(surface.id, "board-back", "", "c4-layer"),
    );
    for (let row = 0; row < 6; row++)
      for (let column = 0; column < 7; column++) {
        const mark = Array.isArray(cells[row])
          ? values(cells[row])[column]
          : cells[row * 7 + column];
        if (!mark || row * 7 + column === movingCell) continue;
        const disc = surface.assets.gameImage(
          surface.id,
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
          const ring = surface.assets.gameImage(
            surface.id,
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
      const disc = surface.assets.gameImage(
        surface.id,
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
      surface.assets.gameImage(surface.id, "board-front", "", "c4-layer front"),
    );
    const viewport = element("div", "c4-viewport");
    viewport.append(stage);
    surface.content.append(columns, viewport);
    surface.nextRound(ended);
  }
}
