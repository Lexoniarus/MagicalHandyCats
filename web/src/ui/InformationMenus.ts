import { SpeechPagesEvidence } from "./SpeechPresentation.ts";

import type { CatView } from "../bridge/contracts.ts";

import type { MenuSurface } from "./MenuSurface.ts";

import { button, paragraph } from "./dom.ts";

import { pageItems, record, textPages, values, wording } from "./model.ts";

/** Presentation of information menus; gameplay remains in Python. */

export class InformationMenus {
  private reading = new SpeechPagesEvidence();

  private cueIdentity = "";

  private paint = 0;

  speechPanel(surface: MenuSurface, view: CatView): void {
    cancelAnimationFrame(this.paint);

    if (surface.cue.identity !== this.cueIdentity) {
      this.cueIdentity = surface.cue.identity;

      this.reading = new SpeechPagesEvidence();
    }

    const speech = surface.cue.value ?? view.speech;

    if (!speech.text) {
      surface.body.append(
        paragraph("Pochi hat gerade nichts Neues zu erzählen."),
      );

      return;
    }

    const pages = textPages(speech.text, 320);

    surface.textPage = Math.min(surface.textPage, pages.length - 1);

    const page = surface.textPage;

    const text = paragraph(pages[page] ?? "", "spoken-text");

    surface.body.append(text);

    if (page > 0)
      surface.body.append(
        button("Vorherige Seite", () => {
          surface.textPage--;
          surface.renderPanel();
        }),
      );

    const final = page === pages.length - 1;

    const next = button(
      final
        ? speech.story || speech.active
          ? "Weiter"
          : "Gelesen"
        : "Weiterlesen",
      () => {
        if (!final) {
          surface.textPage++;
          surface.renderPanel();
          return;
        }

        void (async () => {
          if (!surface.acknowledgedSpeech.has(speech.id)) {
            const reply = await surface.command("speech_ack", {
              id: speech.id,
              ...surface.cue.receipt(),
            });

            if (!reply?.ok || reply.result === false) return;

            surface.acknowledgedSpeech.add(speech.id);
          }

          if (speech.story || speech.active)
            await surface.command("speech_next", {
              after_speech_id: speech.id,
            });
          else surface.close();
        })();
      },
    );

    next.disabled = true;

    surface.body.append(
      next,
      paragraph(`${page + 1} / ${pages.length}`, "secondary"),
    );

    const sample = (): void => {
      if (!text.isConnected) return;

      const rect = text.getBoundingClientRect();

      const dialog = surface.body.closest<HTMLElement>(".cat-dialog");

      const container = dialog?.getBoundingClientRect();

      const shown =
        !document.hidden &&
        Boolean(
          dialog &&
          !dialog.hidden &&
          container &&
          rect.height > 0 &&
          rect.top >= container.top &&
          rect.bottom <= container.bottom &&
          text.scrollHeight <= text.clientHeight &&
          text.scrollWidth <= text.clientWidth,
        );

      const complete = this.reading.sample(
        speech.id,
        page,
        pages.length,
        shown,
        performance.now(),
      );

      next.disabled = final ? !complete : !this.reading.has(speech.id, page);

      if (next.disabled && !document.hidden && dialog && !dialog.hidden)
        this.paint = requestAnimationFrame(sample);
    };

    this.paint = requestAnimationFrame(sample);
  }

  destroy(): void {
    cancelAnimationFrame(this.paint);
  }

  horoscopePanel(surface: MenuSurface, view: CatView): void {
    surface.body.append(
      surface.action("Horoskop vorlesen lassen", "horoscope", {}, true),
    );

    if (!view.settings.zodiac_sign)
      surface.body.append(
        paragraph("Für das Horoskop braucht Pochi dein Sternzeichen."),

        surface.menu("Sternzeichen wählen", "settings"),
      );

    if (view.speech.active)
      surface.body.append(surface.menu("Pochi zuhören", "speech"));

    const days = values(view.horoscope.days);

    for (const value of days) {
      const day = record(value);

      surface.body.append(
        paragraph(
          `${wording(day.date)}${day.completed ? " · schon gelesen" : ""}`,

          "secondary",
        ),
      );
    }
  }

  listText(surface: MenuSurface, entries: string[], empty: string): void {
    const items = entries.filter(Boolean);

    if (!items.length) {
      surface.body.append(paragraph(empty));

      return;
    }

    for (const text of pageItems(items, surface.page, 3))
      surface.body.append(paragraph(text));

    surface.body.append(surface.paginate(items.length, 3));
  }

  absencePanel(surface: MenuSurface, view: CatView): void {
    const absence = record(view.absence);

    const lines: string[] = [];

    for (const [key, label] of [
      ["food", "Futter verbraucht"],

      ["water", "Wasser verbraucht"],

      ["food_consumed", "Futter verbraucht"],

      ["water_consumed", "Wasser verbraucht"],

      ["food_remaining", "Futter übrig"],

      ["water_remaining", "Wasser übrig"],
    ]) {
      const value = absence[key ?? ""];

      if (typeof value === "number") lines.push(`${label}: ${value}`);
    }

    this.listText(
      surface,

      lines,

      "Pochi hat ihren Futter- und Wasservorrat während deiner Abwesenheit genutzt.",
    );

    surface.body.append(
      paragraph(
        `Noch im Vorrat: ${values(view.bowls.food).length} Futter · ${values(view.bowls.water).length} Wasser.`,

        "secondary",
      ),

      surface.action("Weiter zu Pochi", "absence_ack"),
    );
  }
}
