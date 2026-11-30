/** Fetch exactly the sealed bytes, including recovery after browser cache eviction. */
export async function fetchVerified(url, record, fetcher = fetch, cryptography = crypto) {
  const response = await fetcher(url, {cache: 'no-store'});
  if (!response.ok) throw new Error('Unvollständiges Spielpaket');
  const bytes = await response.clone().arrayBuffer();
  const hash = Array.from(new Uint8Array(await cryptography.subtle.digest('SHA-256', bytes)),
    value => value.toString(16).padStart(2, '0')).join('');
  if (bytes.byteLength !== record.size || hash !== record.sha256) {
    throw new Error('Paketprüfung fehlgeschlagen. Bitte alle Spielfenster schließen und erneut öffnen.');
  }
  return response;
}
