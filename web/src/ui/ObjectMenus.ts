import type { CatView } from "../bridge/contracts.ts";
import type { MenuSurface } from "./MenuSurface.ts";
import { button, element, paragraph } from "./dom.ts";
import {
  itemDisplayName,
  numeric,
  pageItems,
  record,
  wording,
} from "./model.ts";

const FOOD_NAMES: Record<string, string> = {
  dry_food: "Trockenfutter",
  wet_food: "Nassfutter",
  cat_treat: "Katzenleckerli",
};

/** Presentation of object menus; gameplay remains in Python. */
export class ObjectMenus {
  itemsPanel(surface: MenuSurface, view: CatView): void {
    const live = view.objects.filter(
      (item) => !["consumed", "removed"].includes(wording(item.state)),
    );
    for (const item of pageItems(live, surface.page, 3)) {
      const label = itemDisplayName(
        item.definition_id,
        wording(item.label, "Gegenstand"),
      );
      surface.body.append(
        button(
          `${label} · ${this.itemState(surface, wording(item.state))}`,
          () => {
            surface.chosenItem = wording(item.instance_id);
            surface.open("item");
          },
        ),
      );
    }
    surface.body.append(surface.paginate(live.length, 3));
    const row = element("div", "action-row");
    for (const id of Object.keys(FOOD_NAMES))
      row.append(
        surface.action(
          `${FOOD_NAMES[id]} hinlegen`,
          "place",
          { definition_id: id, x: 84, depth: 50 },
          true,
        ),
      );
    surface.body.append(
      row,
      paragraph(
        "Du kannst einen Gegenstand im Zimmer ziehen oder antippen.",
        "secondary",
      ),
    );
  }

  itemState(_surface: MenuSurface, state: string): string {
    return (
      (
        {
          resting: "im Zimmer",
          user_held: "bei dir",
          pet_held: "bei Pochi",
          falling: "fällt",
          bouncing: "in Bewegung",
        } as Record<string, string>
      )[state] ?? "Gegenstand"
    );
  }

  itemPanel(surface: MenuSurface, view: CatView): void {
    const item = view.objects.find(
      (value) => value.instance_id === surface.chosenItem,
    );
    if (!item) {
      surface.body.append(
        paragraph("Dieser Gegenstand ist nicht mehr verfügbar."),
      );
      return;
    }
    const instance_id = wording(item.instance_id);
    const revision = numeric(item.revision);
    surface.title.textContent = itemDisplayName(item.definition_id);
    if (item.definition_id === "cat_box") {
      surface.body.append(
        paragraph(
          "Pochi nutzt den Karton von selbst zum Spielen und Verstecken.",
        ),
        paragraph(
          "Du kannst den leeren Karton im Zimmer an eine freie Stelle ziehen.",
        ),
      );
      return;
    }
    if (item.definition_id === "toy_mouse" && item.state === "pet_held") {
      surface.body.append(
        paragraph(this.itemState(surface, wording(item.state))),
        paragraph(
          "Die Spielmaus bleibt zum Spielen da. Pochi kann sich selbst mit ihr beschäftigen und bringt sie danach zurück.",
        ),
        surface.action(
          "Wieder ablegen",
          "item_put_down",
          { instance_id, revision, x: 84, depth: 50 },
          true,
        ),
      );
      return;
    }
    surface.body.append(
      paragraph(this.itemState(surface, wording(item.state))),
      surface.action(
        "Pochi anbieten",
        "offer",
        { instance_id, revision },
        true,
      ),
      surface.action(
        "In die Zimmermitte legen",
        "move",
        { instance_id, revision, x: 84, depth: 50 },
        true,
      ),
    );
    if (item.state === "pet_held") {
      const interaction =
        wording(item.interaction_id) ||
        wording(record(view.last_result).interaction_id) ||
        wording(surface.lastResult.interaction_id);
      const consume = surface.action(
        "Verwenden lassen",
        "item_consume",
        { instance_id, interaction_id: interaction },
        true,
      );
      consume.disabled = !interaction;
      surface.body.append(
        consume,
        surface.action(
          "Wieder ablegen",
          "item_put_down",
          { instance_id, revision, x: 84, depth: 50 },
          true,
        ),
      );
    }
  }
}
