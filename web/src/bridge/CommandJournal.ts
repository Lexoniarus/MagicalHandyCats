export interface JournalStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}
export interface PendingCommand {
  requestId: string;
  installationId: string;
}
const unjournaled = new Set([
  "initialize",
  "reconcile",
  "snapshot",
  "forecast",
  "tick",
  "suspend",
  "resume",
  "speech_ack",
  "item_inspected",
  "object_feedback_ack",
  "frontend_activity",
  "retry_save",
]);

/** Persist request identity before admission; never replay an uncertain effect. */
export class CommandJournal {
  private retained: PendingCommand | null = null;
  private installation = "";
  private unreadable = false;
  constructor(
    private readonly storage: () => JournalStorage = () => localStorage,
    private readonly uuid: () => string = () => crypto.randomUUID(),
  ) {}

  get installationId(): string {
    return this.installation;
  }
  get pending(): PendingCommand | null {
    return this.retained ? { ...this.retained } : null;
  }
  get requiresRecovery(): boolean {
    return this.unreadable || this.retained !== null;
  }

  restore(): void {
    const storage = this.storage();
    this.installation = storage.getItem("mhc:installation") || this.uuid();
    storage.setItem("mhc:installation", this.installation);
    let value: unknown;
    try {
      value = JSON.parse(storage.getItem("mhc:pending") || "null");
    } catch {
      this.unreadable = true;
      throw new Error("Der letzte Vorgang konnte nicht gelesen werden.");
    }
    if (value === null) return;
    if (typeof value !== "object" || !this.validPending(value)) {
      this.unreadable = true;
      throw new Error(
        "Der letzte Vorgang hat keine gültige Kennung. Er wird nicht automatisch wiederholt.",
      );
    }
    this.retained = {
      requestId: value.requestId,
      installationId: value.installationId,
    };
  }
  private validPending(value: object): value is PendingCommand {
    const row = value as Record<string, unknown>;
    return [row.requestId, row.installationId].every(
      (part) =>
        typeof part === "string" && part.length > 0 && part.length <= 256,
    );
  }
  retain(name: string, requestId: string): void {
    if (unjournaled.has(name)) return;
    const retained = { requestId, installationId: this.installation };
    this.storage().setItem("mhc:pending", JSON.stringify(retained));
    this.retained = retained;
  }
  clear(): void {
    this.storage().removeItem("mhc:pending");
    this.retained = null;
    this.unreadable = false;
  }
}
