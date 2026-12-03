import type { GamePresenter, GameSurface } from "./GameSurface.ts";
import { element } from "../ui/dom.ts";
import { record, values, wording } from "../ui/model.ts";

/** TicTacToe projection and accessible controls. */
export class TicTacToePresenter implements GamePresenter {
  render(surface: GameSurface): void {
    const board = record(surface.data.board);
    const cells = values(board.cells);
    const winning = values(board.winning_line);
    const ended = board.winner !== null && board.winner !== undefined;
    surface.status.textContent = ended
      ? board.winner === "X"
        ? "Du gewinnst!"
        : board.winner === "O"
          ? "Die Katze gewinnt!"
          : "Unentschieden."
      : board.turn === "X" && !surface.data.busy
        ? "Du bist am Zug."
        : "Die Katze ist am Zug …";
    const grid = element("div", "ttt-board");
    grid.style.backgroundImage = `url("${surface.assets.url(surface.assets.gameKey(surface.id, "board"))}")`;
    grid.setAttribute("role", "group");
    grid.setAttribute("aria-label", "Tic-Tac-Toe-Felder");
    for (let i = 0; i < 9; i++) {
      const mark = wording(cells[i]);
      const node = surface.control("", "choose", i);
      node.dataset.focus = `ttt-${i}`;
      node.setAttribute("aria-label", `Feld ${i + 1}: ${mark || "leer"}`);
      node.disabled ||= Boolean(mark || ended || board.turn !== "X");
      node.className = `ttt-cell${winning.includes(i) ? " winning" : ""}`;
      if (winning.includes(i))
        node.style.backgroundImage = `url("${surface.assets.url(surface.assets.gameKey(surface.id, "winning-cell"))}")`;
      if (mark)
        node.append(
          surface.assets.gameImage(
            surface.id,
            mark === "X" ? "mark-x" : "mark-o",
            mark,
          ),
        );
      grid.append(node);
    }
    surface.content.append(grid);
    surface.nextRound(ended);
  }
}
