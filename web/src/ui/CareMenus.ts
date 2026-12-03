import type { CatView } from "../bridge/contracts.ts";
import type { MenuSurface } from "./MenuSurface.ts";
import { button, element, paragraph } from "./dom.ts";
import {
  GAME_LABELS,
  foodRefillCapacity,
  numeric,
  pageItems,
  record,
  socialStatusLabel,
  textPages,
  values,
  wording,
} from "./model.ts";

const FOOD_NAMES: Record<string, string> = {
  dry_food: "Trockenfutter",
  wet_food: "Nassfutter",
  cat_treat: "Katzenleckerli",
};
const NEEDS: [string, string][] = [
  ["satiety", "Sättigung"],
  ["energy", "Energie"],
  ["fun", "Spaß"],
  ["social", "Gesellschaft"],
  ["affection", "Zuneigung"],
  ["hygiene", "Hygiene"],
  ["hydration", "Wasser"],
];

/** Presentation of care menus; gameplay remains in Python. */
export class CareMenus {
  statusPanel(surface: MenuSurface, view: CatView): void {
    const grid = element("div", "needs-grid");
    for (const [key, label] of NEEDS) {
      const value = numeric(view.pet[key]);
      const entry = element("div", "need");
      const meter = element("meter");
      meter.min = 0;
      meter.max = 100;
      meter.value = value;
      meter.setAttribute("aria-label", label);
      const gauge = element("div", "need-meter");
      gauge.append(meter);
      entry.append(
        element("span", "", label),
        gauge,
        element("strong", "", `${Math.round(value)} / 100`),
      );
      grid.append(entry);
    }
    surface.body.append(
      grid,
      paragraph(
        `Stimmung: ${Math.round(view.pet.mood)} · Freundschaft: ${Math.round(view.pet.friendship)}`,
      ),
      surface.menu("Wünsche", "wishes"),
      surface.menu("Stimmungseinflüsse ansehen", "moodlets"),
    );
    const moodlets = values(view.pet.moodlets);
    if (moodlets.length)
      surface.body.append(
        paragraph(
          moodlets
            .slice(0, 2)
            .map((v) => wording(record(v).text) || wording(record(v).label))
            .filter(Boolean)
            .join(" · "),
        ),
      );
  }

  moodletsPanel(surface: MenuSurface, view: CatView): void {
    const moodlets = values(view.pet.moodlets);
    if (!moodlets.length) {
      surface.body.append(
        paragraph(
          "Pochis Stimmung wird gerade von nichts Besonderem beeinflusst.",
        ),
      );
      return;
    }
    for (const value of pageItems(moodlets, surface.page, 2)) {
      const moodlet = record(value);
      const entry = element("article", "wish-detail");
      entry.append(
        element(
          "h3",
          "",
          wording(moodlet.label) ||
            wording(moodlet.title) ||
            "Stimmungseinfluss",
        ),
      );
      const pages = textPages(
        wording(moodlet.description) || wording(moodlet.text),
        180,
      );
      entry.append(
        paragraph(pages[Math.min(surface.textPage, pages.length - 1)] ?? ""),
      );
      if (pages.length > 1)
        entry.append(
          button("Beschreibung weiter", () => {
            surface.textPage = (surface.textPage + 1) % pages.length;
            surface.renderPanel();
          }),
        );
      const points = numeric(moodlet.mood_points);
      entry.append(
        paragraph(
          `Stufe ${numeric(moodlet.level, 1)} · Stimmung ${points >= 0 ? "+" : ""}${points}`,
          "secondary",
        ),
      );
      entry.append(
        paragraph(
          moodlet.decay_paused
            ? "Dieser Einfluss klingt gerade nicht weiter ab."
            : `Noch etwa ${Math.ceil(numeric(moodlet.remaining_stage_seconds) / 60)} Minuten in dieser Stufe.`,
          "secondary",
        ),
      );
      surface.body.append(entry);
    }
    surface.body.append(surface.paginate(moodlets.length, 2));
  }

  wishesPanel(surface: MenuSurface, view: CatView): void {
    if (!view.pet.wishes.length) {
      surface.body.append(paragraph("Pochi hat gerade keinen neuen Wunsch."));
      return;
    }
    for (const wish of pageItems(view.pet.wishes, surface.page, 2)) {
      const entry = element("article", "wish-detail");
      entry.append(element("h3", "", surface.wishTitle(wish)));
      const detail = wording(wish.description) || wording(wish.detail);
      if (detail) entry.append(paragraph(detail));
      if (wish.restriction_text)
        entry.append(paragraph(wording(wish.restriction_text), "secondary"));
      const progress = record(wish.game);
      if (Object.keys(progress).length)
        entry.append(
          paragraph(
            `Runden: ${numeric(progress.completed_rounds)} / ${numeric(progress.required_count)} · Siege: ${numeric(progress.wins)}`,
            "secondary",
          ),
        );
      if (wish.remaining_seconds > 0)
        entry.append(
          paragraph(
            `Noch etwa ${Math.ceil(wish.remaining_seconds / 60)} Minuten`,
            "secondary",
          ),
        );
      const row = element("div", "action-row");
      row.append(
        surface.action(
          wish.pinned ? "Lösen" : "Merken",
          "wish_pin",
          { instance_id: wish.instance_id, pinned: !wish.pinned },
          true,
        ),
        surface.action(
          "Verwerfen",
          "wish_dismiss",
          { instance_id: wish.instance_id },
          true,
        ),
      );
      entry.append(row);
      surface.body.append(entry);
    }
    surface.body.append(surface.paginate(view.pet.wishes.length, 2));
  }

  foodPanel(surface: MenuSurface, view: CatView): void {
    const stock = values(view.bowls.food);
    surface.body.append(
      paragraph(
        `Im Napf: ${stock.length} / ${numeric(view.bowls.capacity, 4)} Portionen`,
      ),
    );
    const foods = view.catalog.filter((item) =>
      Object.hasOwn(
        FOOD_NAMES,
        wording(item.food_id) || wording(item.definition_id),
      ),
    );
    const entries = foods.length
      ? foods
      : Object.keys(FOOD_NAMES).map((food_id) => ({ food_id }));
    for (const entry of pageItems(entries, surface.page, 2)) {
      const id = wording(entry.food_id) || wording(entry.definition_id);
      const row = element("article", "food-choice");
      if (surface.assets.has(`items.${id}`))
        row.append(surface.assets.image(`items.${id}`, "", "item-thumb"));
      const refillCount = foodRefillCapacity(view.bowls);
      const refill = surface.action(
        "Napf auffüllen",
        "bowl_stock",
        { food_id: id, count: refillCount },
        true,
      );
      refill.disabled = refillCount === 0;
      row.append(
        element("h3", "", FOOD_NAMES[id] ?? id),
        surface.action("Direkt füttern", "station_start", {
          station_id: "food_bowl",
          action: "feed",
          food_id: id,
        }),
        refill,
      );
      surface.body.append(row);
    }
    surface.body.append(surface.paginate(entries.length, 2));
  }

  waterPanel(surface: MenuSurface, view: CatView): void {
    const stock = values(view.bowls.water);
    surface.body.append(
      surface.assets.image("room.water", "", "station-illustration"),
      paragraph(
        `Wasservorrat: ${stock.length} / ${numeric(view.bowls.capacity, 4)}`,
      ),
      paragraph(`Wasserversorgung: ${Math.round(view.pet.hydration)} / 100`),
      surface.action("Wasser auffüllen", "bowl_water", {}, true),
      surface.action("Zum Wasser gehen", "station_start", {
        station_id: "water_bowl",
        action: "drink",
      }),
    );
  }

  playPanel(surface: MenuSurface, view: CatView): void {
    if (view.game) {
      surface.body.append(
        paragraph("Deine Partie wartet weiter auf dich."),
        button("Zur gespeicherten Partie", () => surface.close()),
      );
      return;
    }
    const physical = element("div", "action-row");
    physical.append(
      surface.menu("Spielmaus", "mouse"),
      surface.menu("Katzenbaum & Ebenen", "tree"),
    );
    surface.body.append(physical);
    if (view.pet.sleeping) {
      surface.body.append(
        paragraph("Pochi schläft. Wecke sie zuerst bewusst auf."),
        surface.action("Aufwecken", "care", { action: "sleep" }),
      );
      return;
    }
    const readiness = record(record(view).readiness);
    const ready = readiness.ready !== false;
    if (!ready) {
      const needs = element("div", "readiness-reasons");
      needs.append(
        paragraph(
          "Pochi braucht erst etwas Pflege, bevor ihr ein Minispiel beginnt.",
        ),
      );
      for (const reason of values(readiness.reasons))
        needs.append(paragraph(wording(record(reason).text)));
      needs.append(surface.menu("Pochi versorgen", "care"));
      surface.body.append(
        needs,
        paragraph(
          GAME_LABELS[surface.chosenGame] ?? "Spielen",
          "selected-game",
        ),
        this.gameStartButton(surface),
      );
      return;
    }
    const grid = element("div", "game-menu");
    for (const [id, label] of Object.entries(GAME_LABELS)) {
      const select = button(
        label,
        () => {
          surface.chosenGame = id;
          surface.renderPanel();
        },
        "cat-button game-select",
      );
      select.setAttribute("aria-pressed", String(surface.chosenGame === id));
      grid.append(select);
    }
    surface.body.append(
      grid,
      paragraph(GAME_LABELS[surface.chosenGame] ?? "Spielen", "selected-game"),
      this.gameStartButton(surface),
    );
  }

  gameStartButton(surface: MenuSurface): HTMLButtonElement {
    const play = button(
      "",
      () => {
        void surface
          .command("game_open", { game_id: surface.chosenGame })
          .then((reply) => {
            if (reply) surface.close();
          });
      },
      "cat-play-button",
    );
    play.setAttribute("aria-label", "Spielen starten");
    play.append(surface.assets.image("ui.cat_play", "", "cat-play-art"));
    return play;
  }

  carePanel(surface: MenuSurface): void {
    const grid = element("div", "care-menu");
    for (const [label, page, art] of [
      ["Futter auswählen", "food", "room.food"],
      ["Wasser", "water", "room.water"],
      ["Bett", "bed", "room.bed"],
    ]) {
      const action = surface.menu(label ?? "", page ?? "care");
      action.prepend(surface.assets.image(art ?? "room.food", "", "care-icon"));
      grid.append(action);
    }
    const pet = surface.action("Streicheln", "care", { action: "pet" });
    pet.prepend(surface.assets.image("ui.paw", "", "care-icon"));
    const brush = surface.action("Bürsten", "care", { action: "groom" });
    brush.prepend(surface.assets.image("room.brush", "", "care-icon"));
    const cat = surface.menu("Bei Pochi", "cat");
    cat.prepend(surface.assets.image("ui.speech", "", "care-icon"));
    grid.append(pet, brush, cat);
    surface.body.append(grid);
  }

  treePanel(surface: MenuSurface, view: CatView): void {
    const variantRow = element("div", "action-row");
    for (const [id, label] of [
      ["perch", "Mehrstöckig"],
      ["stairs", "Treppenbaum"],
    ]) {
      const select = surface.action(
        label ?? "",
        "room_variant",
        { variant: id },
        true,
      );
      select.classList.toggle("chosen", view.room.variant === id);
      variantRow.append(select);
    }
    surface.body.append(
      variantRow,
      surface.action("Am Katzenbaum spielen", "play_start", {
        station_id: "play_tree",
      }),
    );
    const supports = view.room.supports.filter(
      (item) =>
        item.id.startsWith("tree_") &&
        !["tree_entry", "tree_step", "tree_play"].includes(item.id),
    );
    const visibleSupports = pageItems(supports, surface.page, 3);
    for (const support of visibleSupports) {
      const go = surface.action(
        support.label || "Auf eine Ebene gehen",
        "station_start",
        { station_id: "play_tree", action: "chill", support_id: support.id },
      );
      go.disabled = !support.available;
      surface.body.append(go);
    }
    if (
      visibleSupports.some(
        (support) => support.unavailable_reason === "native_jump_clearance",
      )
    )
      surface.body.append(
        paragraph(
          "Die ausgegrauten Ebenen haben zu wenig Platz für Pochis vollständige Sprungpose.",
          "support-unavailable",
        ),
      );
    surface.body.append(surface.paginate(supports.length, 3));
    if (view.room.support_id.startsWith("tree_"))
      surface.body.append(
        surface.action("Wieder herunterkommen", "call", { x: 84, depth: 50 }),
      );
  }

  socialPanel(surface: MenuSurface, view: CatView): void {
    surface.body.append(
      surface.action("Mit Pochi reden", "care", { action: "talk" }),
      surface.action("Kurzer Witz", "social", { category: "single" }, true),
      surface.action(
        "Witz mit Pointe",
        "social",
        { category: "twopart" },
        true,
      ),
      surface.action(
        "Etwas Wissenswertes",
        "social",
        { category: "fact" },
        true,
      ),
      surface.menu("Horoskopbuch", "horoscope"),
    );
    const status = socialStatusLabel(view.social.status);
    if (status) surface.body.append(paragraph(status, "secondary"));
    const prepared = record(view.social.prepared);
    if (prepared.source)
      surface.body.append(
        surface.link(
          wording(prepared.source),
          wording(prepared.permalink) || wording(prepared.source_url),
        ),
      );
    if (view.speech.active)
      surface.body.append(surface.menu("Pochi zuhören", "speech"));
  }

  settingsPanel(surface: MenuSurface, view: CatView): void {
    if (surface.updateControls)
      surface.body.append(surface.menu("App-Version und Updates", "updates"));
    for (const [key, label] of [
      ["auto_walk", "Selbstständig herumlaufen"],
      ["auto_routine", "Eigene Routinen"],
      ["spontaneous_talk", "Von selbst erzählen"],
      ["online_social", "Online-Witze und Fakten erlauben"],
    ]) {
      const row = element("label", "setting");
      const input = element("input");
      input.type = "checkbox";
      input.checked = view.settings[key ?? ""] === true;
      input.dataset.focus = key;
      input.addEventListener("change", () => {
        void surface.command("settings", { [key ?? ""]: input.checked });
      });
      row.append(input, element("span", "", label));
      surface.body.append(row);
    }
    const label = element("label", "setting");
    label.append(element("span", "", "Sternzeichen"));
    const signs = element("select");
    signs.dataset.focus = "zodiac";
    for (const [id, name] of [
      ["", "Bitte wählen"],
      ["aries", "Widder"],
      ["taurus", "Stier"],
      ["gemini", "Zwillinge"],
      ["cancer", "Krebs"],
      ["leo", "Löwe"],
      ["virgo", "Jungfrau"],
      ["libra", "Waage"],
      ["scorpio", "Skorpion"],
      ["sagittarius", "Schütze"],
      ["capricorn", "Steinbock"],
      ["aquarius", "Wassermann"],
      ["pisces", "Fische"],
    ]) {
      const option = element("option", "", name);
      option.value = id ?? "";
      signs.append(option);
    }
    signs.value = wording(view.settings.zodiac_sign);
    signs.addEventListener("change", () => {
      void surface.command("settings", { zodiac_sign: signs.value || null });
    });
    label.append(signs);
    surface.body.append(label);
  }
}
