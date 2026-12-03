import type { StartupState } from "../bridge/StartupState.ts";
import { startupDeadline } from "../ui/StartupDeadline.ts";

export interface StartupSession {
  readonly started: boolean;
  readonly pendingStartupRecovery: boolean;
  subscribeStartup(listener: (state: StartupState) => void): () => void;
  start(): Promise<void>;
  shutdownForUpdate(): Promise<void>;
  reloadAfterStartupFailure(): void;
  reloadSaved(): void;
}
export interface StartupFrontend {
  initialize(): Promise<void>;
  destroy(): void;
}
export interface StartupUpdates {
  initialize(): Promise<boolean>;
  subscribe(listener: (state: { message: string }) => void): () => void;
  attachShutdown(shutdown: () => Promise<void>): void;
  runRuntimeStart(start: () => Promise<void>): Promise<boolean>;
  restartCurrent(): Promise<void>;
}
export interface StartupFailure {
  message: string;
  diagnostics: string;
  retry(): void;
  recoverSaved?: () => void;
}
export interface StartupSurface {
  begin(migration: boolean): void;
  progress(message: string, phase?: string): void;
  rendering(): void;
  ready(): void;
  stopped(): void;
  failed(failure: StartupFailure): void;
}
export interface StartupFactory<A, S extends StartupSession> {
  loadAssets(): Promise<A>;
  createSession(): S;
  createFrontend(session: S, assets: A): StartupFrontend;
}

/** Compose stages; sessions retain sole ownership of save durability. */
export class StartupCoordinator<A, S extends StartupSession> {
  private session: S | null = null;
  private frontend: StartupFrontend | null = null;
  private quiesced = false;
  private unsubscribeStartup: (() => void) | undefined;
  private task: Promise<void> | null = null;
  private phase = "version";
  private readonly diagnostics: { phase: string; milliseconds: number }[] = [];
  private readonly began: number;

  constructor(
    private readonly updates: StartupUpdates,
    private readonly surface: StartupSurface,
    private readonly factory: StartupFactory<A, S>,
    private readonly migration = false,
    private readonly now: () => number = () => performance.now(),
  ) {
    this.began = now();
  }
  start(): Promise<void> {
    this.task ??= this.run();
    return this.task;
  }
  private mark(phase: string, message: string): void {
    this.phase = phase;
    this.diagnostics.push({
      phase,
      milliseconds: Math.round(this.now() - this.began),
    });
    this.surface.progress(message, phase);
  }
  private async run(): Promise<void> {
    this.surface.begin(this.migration);
    this.updates.attachShutdown(() => this.shutdown());
    const unsubscribeUpdates = this.updates.subscribe((state) => {
      if (!this.session && !this.quiesced) this.surface.progress(state.message);
    });
    try {
      if (!(await this.updates.initialize()) || this.migration) return;
      this.mark("assets", "Katzengrafiken werden geladen …");
      const assets = await startupDeadline("assets", this.factory.loadAssets());
      if (this.quiesced) return;
      this.session = this.factory.createSession();
      this.unsubscribeStartup = this.session.subscribeStartup((state) => {
        if (!this.quiesced) this.mark(state.phase, state.message);
      });
      if (!(await this.updates.runRuntimeStart(() => this.session!.start())))
        return;
      if (this.quiesced) return;
      this.unsubscribeStartup();
      this.mark("renderer", "Das Katzenzimmer wird gezeichnet …");
      this.frontend = this.factory.createFrontend(this.session, assets);
      this.surface.rendering();
      await startupDeadline("renderer", this.frontend.initialize());
      if (this.quiesced) return;
      this.mark("ready", "Pochi ist bereit.");
      this.surface.ready();
    } catch (error) {
      this.fail(error);
    } finally {
      unsubscribeUpdates();
    }
  }
  private async shutdown(): Promise<void> {
    await this.session?.shutdownForUpdate();
    this.quiesced = true;
    this.unsubscribeStartup?.();
    this.frontend?.destroy();
    this.frontend = null;
    this.surface.stopped();
  }
  private fail(error: unknown): void {
    this.unsubscribeStartup?.();
    if (this.quiesced) return;
    this.frontend?.destroy();
    this.frontend = null;
    if (!this.session) this.updates.attachShutdown(async () => undefined);
    this.surface.failed({
      message:
        error instanceof Error
          ? error.message
          : "Das Zimmer konnte nicht gestartet werden.",
      diagnostics: JSON.stringify(
        {
          protocol: "cat-startup-diagnostic/v1",
          phase: this.phase,
          stages: this.diagnostics,
        },
        null,
        2,
      ),
      retry: () => this.retry(),
      ...(this.session?.pendingStartupRecovery
        ? { recoverSaved: () => this.session!.reloadSaved() }
        : {}),
    });
  }
  private retry(): void {
    if (this.session && !this.session.started)
      this.session.reloadAfterStartupFailure();
    else void this.updates.restartCurrent().catch(() => undefined);
  }
}
