export type VisualStartupPhase = "assets" | "renderer";

const LIMITS: Readonly<Record<VisualStartupPhase, number>> = {
  assets: 120_000,
  renderer: 60_000,
};
const ERRORS: Readonly<Record<VisualStartupPhase, string>> = {
  assets:
    "Die Katzengrafiken konnten nicht rechtzeitig geladen werden. Bitte die Verbindung prüfen und erneut versuchen.",
  renderer:
    "Das Katzenzimmer konnte nicht rechtzeitig gezeichnet werden. Bitte den Start erneut versuchen.",
};

/** Bound visual boot work without allowing its late result to reveal the room. */
export async function startupDeadline<T>(
  phase: VisualStartupPhase,
  task: Promise<T>,
  milliseconds = LIMITS[phase],
): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      task,
      new Promise<never>((_, reject) => {
        timer = setTimeout(
          () => reject(new Error(ERRORS[phase])),
          milliseconds,
        );
      }),
    ]);
  } finally {
    clearTimeout(timer);
  }
}
