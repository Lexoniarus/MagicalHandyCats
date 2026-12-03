import { AssetCatalog } from "../room/AssetCatalog.ts";
import { GameDraft } from "./GameDraft.ts";
import type { Data } from "../ui/model.ts";

/** Presentation-only dependencies. All game decisions arrive from Python. */
export interface GameSurface {
  assets: AssetCatalog;
  data: Data;
  id: string;
  sleeping: boolean;
  shortView: boolean;
  draft: GameDraft;
  content: HTMLElement;
  status: HTMLElement;
  score: HTMLElement;
  control(label: string, action: string, value?: unknown): HTMLButtonElement;
  pager(key: string, count: number, size: number): HTMLElement;
  nextRound(visible: boolean): void;
  render(): void;
}
export interface GamePresenter {
  render(surface: GameSurface): void;
}
