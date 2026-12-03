import type { GamePresenter, GameSurface } from "./GameSurface.ts";
import { button, element } from "../ui/dom.ts";
import {
  cardAsset,
  cardLabel,
  pageItems,
  record,
  values,
  wording,
} from "../ui/model.ts";

/** Blackjack projection and accessible controls. */
export class BlackjackPresenter implements GamePresenter {
  render(surface: GameSurface): void {
    const table = record(surface.data.table);
    const dealerHand = record(surface.data.hand);
    const allowed = table.phase === "player" && !surface.data.busy;
    const result = wording(table.result);
    surface.status.textContent = result
      ? result === "win"
        ? "Du gewinnst!"
        : result === "loss"
          ? "Die Katze gewinnt."
          : "Unentschieden."
      : allowed
        ? "Noch eine Karte oder halten?"
        : "Die Karten werden gegeben …";
    if (surface.shortView) {
      const switcher = element("div", "action-row");
      for (const [key, label] of [
        [0, "Katzenkarten"],
        [1, "Deine Karten"],
      ] as const) {
        switcher.append(
          button(label, () => {
            surface.draft.pages.set("bj-hand", key);
            surface.render();
          }),
        );
      }
      surface.content.append(switcher);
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
      if (
        surface.shortView &&
        index !== (surface.draft.pages.get("bj-hand") ?? 1)
      )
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
      for (const card of pageItems(
        cards,
        surface.draft.pages.get(key) ?? 0,
        2,
      )) {
        row.append(
          surface.assets.image(cardAsset(card), cardLabel(card), "bj-card"),
        );
      }
      group.append(row, surface.pager(key, cards.length, 2));
      surface.content.append(group);
    }
    const actions = element("div", "action-row");
    const hit = surface.control("Karte", "hit");
    const stand = surface.control("Halten", "stand");
    hit.disabled ||= !allowed;
    stand.disabled ||= !allowed;
    actions.append(hit, stand);
    surface.content.append(actions);
    surface.nextRound(Boolean(result));
  }
}
