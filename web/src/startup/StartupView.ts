import { button, element, paragraph } from "../ui/dom.ts";
import type { StartupFailure, StartupSurface } from "./StartupCoordinator.ts";

/** A single loading surface, separate from persistent update controls. */
export class StartupView implements StartupSurface {
  private readonly boot = element("section", "boot-progress");
  private readonly text = paragraph("App-Version wird ermittelt …");
  constructor(private readonly host: HTMLElement) {}
  begin(migration: boolean): void {
    this.boot.setAttribute("role", "status");
    this.boot.setAttribute("aria-live", "polite");
    this.boot.append(
      element(
        "h1",
        "",
        migration
          ? "Pochis Update wird eingerichtet"
          : "Pochis Zimmer wird vorbereitet",
      ),
      this.text,
    );
    this.host.inert = false;
    this.host.classList.add("runtime-starting");
    this.host.setAttribute("aria-busy", "true");
    this.host.replaceChildren(this.boot);
  }
  progress(message: string, phase?: string): void {
    this.text.textContent = message;
    if (phase) this.boot.dataset.phase = phase;
  }
  rendering(): void {
    this.host.append(this.boot);
  }
  ready(): void {
    this.boot.remove();
    this.reveal();
  }
  stopped(): void {
    this.host.replaceChildren(
      paragraph(
        "Dein Spielstand ist gesichert. Dieses Zimmer ist für den Neustart angehalten. Die Updateanzeige bleibt erreichbar.",
        "boot-message",
      ),
    );
    this.host.inert = true;
    this.host.classList.remove("runtime-starting");
    this.host.removeAttribute("aria-busy");
  }
  failed(failure: StartupFailure): void {
    const panel = element("section", "boot-error");
    panel.append(
      element("h1", "", "Pochi braucht noch einen Moment"),
      paragraph(failure.message),
      paragraph("App-Version und Updates bleiben oben erreichbar."),
      button("Erneut versuchen", failure.retry),
    );
    if (failure.recoverSaved)
      panel.append(
        paragraph(
          "Der letzte Vorgang konnte nicht sicher zugeordnet werden. Er wird nicht automatisch wiederholt. Du kannst den bestätigten Spielstand öffnen.",
        ),
        button("Gespeicherten Spielstand öffnen", failure.recoverSaved),
      );
    const details = element("details", "startup-diagnostics");
    details.append(
      element("summary", "", "Startdiagnose anzeigen"),
      element("pre", "", failure.diagnostics),
    );
    panel.append(details);
    this.host.replaceChildren(panel);
    this.reveal();
  }
  private reveal(): void {
    this.host.classList.remove("runtime-starting");
    this.host.removeAttribute("aria-busy");
    this.host.inert = false;
  }
}
