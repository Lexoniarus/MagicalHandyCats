/** Browser boot progress is presentation-only and never grants gameplay effects. */
export type StartupPhase =
  | "starting"
  | "loading-runtime"
  | "restoring-save"
  | "loading-core"
  | "initializing-session"
  | "flushing-save"
  | "reconciling"
  | "ready"
  | "error";

export interface StartupState {
  phase: StartupPhase;
  message: string;
}

export interface StartupProgress {
  protocol: "cat-startup/v1";
  phase: StartupPhase;
}

export const STARTUP_MESSAGES: Readonly<Record<StartupPhase, string>> = {
  starting: "Pochi bereitet den Start vor …",
  "loading-runtime": "Die Spielumgebung wird geladen …",
  "restoring-save": "Dein Spielstand wird geöffnet …",
  "loading-core": "Die Spielfunktionen werden geladen …",
  "initializing-session": "Pochis Spielstand wird geprüft …",
  "flushing-save": "Dein Spielstand wird sicher gespeichert …",
  reconciling: "Der letzte gespeicherte Vorgang wird geprüft …",
  ready: "Pochi ist bereit.",
  error: "Der Spielstart konnte nicht abgeschlossen werden.",
};
