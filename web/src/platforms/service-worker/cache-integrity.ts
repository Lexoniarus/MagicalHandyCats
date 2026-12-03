import type { FileSeal } from "./ports.ts";

/** Verify immutable bytes both on installation and after browser cache eviction. */
export async function fetchVerified(
  url: string,
  seal: FileSeal,
  fetcher: typeof fetch = fetch,
  cryptography: Pick<Crypto, "subtle"> = crypto,
): Promise<Response> {
  const response = await fetcher(url, { cache: "no-store" });
  if (!response.ok) throw new Error("Unvollständiges Spielpaket");
  const bytes = await response.clone().arrayBuffer();
  const hash = Array.from(
    new Uint8Array(await cryptography.subtle.digest("SHA-256", bytes)),
    (value) => value.toString(16).padStart(2, "0"),
  ).join("");
  if (bytes.byteLength !== seal.size || hash !== seal.sha256) {
    throw new Error(
      "Paketprüfung fehlgeschlagen. Bitte alle Spielfenster schließen und erneut öffnen.",
    );
  }
  return response;
}
