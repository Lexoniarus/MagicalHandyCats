import type {
  BrowserUpdates,
  UpdateState,
} from "../platforms/browser/BrowserUpdates.ts";
import { button, element, paragraph } from "./dom.ts";

export type UpdateSource = Pick<
  BrowserUpdates,
  "subscribe" | "check" | "apply" | "restartCurrent"
>;

const PHASE_LABELS: Record<UpdateState["phase"], string> = {
  idle: "Updates auf Wunsch prüfen",
  checking: "Suche nach Updates …",
  downloading: "Update wird geladen …",
  current: "Diese Version ist aktuell",
  ready: "Update bereit",
  preparing: "Spielstand wird gesichert …",
  applying: "Update wird geöffnet …",
  blocked: "Neustart wartet – Details öffnen",
  error: "Update nicht abgeschlossen – Details öffnen",
};

/** Stable presentation of the browser update owner's state; no lifecycle effects. */
export class UpdateControls {
  readonly element = element("section", "update-controls");
  private version = element("span", "update-running");
  private phase = element("span", "update-phase");
  private detail = element("div", "update-details");
  private installed = element("p", "update-identity");
  private available = element("p", "update-identity");
  private message = paragraph("", "update-message");
  private check: HTMLButtonElement;
  private restart: HTMLButtonElement;
  private reopen: HTMLButtonElement;
  private toggle: HTMLButtonElement | null = null;
  private unsubscribe: () => void;

  constructor(updates: UpdateSource, compact = false) {
    this.element.setAttribute("aria-label", "App-Version und Updates");
    this.phase.setAttribute("role", "status");
    this.phase.setAttribute("aria-live", "polite");
    this.check = button("Nach Updates suchen", () => {
      void updates.check().catch(() => undefined);
    });
    this.restart = button("Jetzt neu starten", () => {
      void updates.apply().catch(() => undefined);
    });
    this.reopen = button("Diese Version neu öffnen", () => {
      void updates.restartCurrent().catch(() => undefined);
    });
    this.check.classList.add("update-check");
    this.restart.classList.add("update-restart");
    const actions = element("div", "update-actions");
    actions.append(this.check, this.restart, this.reopen);
    this.message.setAttribute("role", "status");
    this.message.setAttribute("aria-live", "polite");
    this.detail.append(this.installed, this.available, this.message, actions);
    if (compact) {
      this.element.classList.add("update-shell");
      this.toggle = button("", () => this.expand(this.detail.hidden === true));
      this.toggle.className = "update-summary";
      this.toggle.setAttribute("aria-label", "App-Version und Updates öffnen");
      this.toggle.append(this.version, this.phase);
      this.detail.id = "app-update-details";
      this.toggle.setAttribute("aria-controls", this.detail.id);
      this.element.append(this.toggle, this.detail);
      this.expand(false);
    } else {
      this.element.append(
        element("h3", "", "App-Version und Updates"),
        this.detail,
      );
    }
    this.unsubscribe = updates.subscribe((state) => this.render(state));
  }

  private expand(open: boolean): void {
    this.detail.hidden = !open;
    this.toggle?.setAttribute("aria-expanded", String(open));
    this.toggle?.setAttribute(
      "aria-label",
      `App-Version und Updates ${open ? "schließen" : "öffnen"}`,
    );
  }

  private render(state: UpdateState): void {
    const source = state.running.sourceCommit;
    const id = state.running.packageId;
    this.element.dataset.phase = state.phase;
    this.element.dataset.sourceCommit = source ?? "";
    this.element.dataset.packageId = id ?? "";
    this.version.textContent = `Version ${source?.slice(0, 7) ?? "wird ermittelt"} · Paket ${id?.slice(0, 8) ?? "unbekannt"}`;
    this.version.title = `Quellstand: ${source ?? "unbekannt"}; Paket: ${id ?? "unbekannt"}`;
    this.phase.textContent = PHASE_LABELS[state.phase];
    this.installed.textContent = `Geöffnete Version: ${source ?? "noch nicht ermittelt"} · Paket: ${id ?? "noch nicht ermittelt"}`;
    this.available.hidden = !state.available;
    this.available.textContent = state.available
      ? `Verfügbar: ${state.available.sourceCommit ?? "unbekannter Quellstand"} · Paket: ${state.available.packageId ?? "noch nicht ermittelt"}`
      : "";
    this.message.textContent = state.message;
    if (this.toggle) this.toggle.title = state.message;
    const busy = ["checking", "downloading", "preparing", "applying"].includes(
      state.phase,
    );
    this.check.disabled = busy;
    this.restart.hidden =
      !state.available && !["blocked", "error"].includes(state.phase);
    this.restart.disabled = !state.canRestart || busy;
    this.reopen.hidden = !["blocked", "error"].includes(state.phase);
    this.reopen.disabled = busy;
    this.element.setAttribute("aria-busy", String(busy));
  }

  destroy(): void {
    this.unsubscribe();
    this.element.remove();
  }
}
