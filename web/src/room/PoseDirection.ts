/** Native source direction for the measured locomotion/preparation poses. */
export function poseDirection(
  clip: string,
  canonicalFacing: number,
  nativeFacing?: number,
): number {
  const source =
    nativeFacing === -1 || nativeFacing === 1
      ? nativeFacing
      : clip === "idle"
        ? -1
        : 1;
  return (canonicalFacing < 0 ? -1 : 1) * source;
}
