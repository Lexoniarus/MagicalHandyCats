/** Narrow worker dependencies; update rules never read ambient worker globals. */
export interface PackageIdentity {
  readonly packageId: string;
  readonly sourceCommit: string | null;
}

export interface FileSeal {
  readonly size: number;
  readonly sha256: string;
}

export interface WorkerConfiguration {
  readonly cacheName: string;
  readonly files: Readonly<Record<string, FileSeal>>;
  readonly identity: PackageIdentity;
}

export interface WindowPort {
  readonly id: string;
  readonly url: string;
  postMessage(message: unknown, transfer?: Transferable[]): void;
}

export interface WorkerTargetPort {
  postMessage(message: unknown, transfer?: Transferable[]): void;
}

export interface WorkerLocks {
  request<T>(
    name: string,
    options: { ifAvailable: true },
    callback: (lock: { readonly name: string } | null) => Promise<T> | T,
  ): Promise<T>;
}

export interface LifetimeEvent {
  waitUntil(promise: Promise<unknown>): void;
}

export interface UpdateMessageEvent extends LifetimeEvent {
  readonly data: unknown;
  readonly ports: readonly Pick<MessagePort, "postMessage">[];
  readonly source: { readonly url: string } | null;
}

export interface FetchEventPort {
  readonly request: Request;
  respondWith(response: Promise<Response>): void;
}

export interface WorkerEnvironment {
  readonly root: URL;
  readonly configuration: WorkerConfiguration;
  readonly caches: CacheStorage;
  readonly clients: {
    matchAll(): Promise<readonly WindowPort[]>;
    claim(): Promise<void>;
  };
  readonly registration: {
    readonly installing: unknown | null;
    readonly waiting: WorkerTargetPort | null;
  };
  readonly locks: WorkerLocks | undefined;
  readonly createChannel: () => MessageChannel;
  readonly schedule: (callback: () => void, delay: number) => number;
  readonly cancel: (timer: number) => void;
  readonly skipWaiting: () => Promise<void>;
  readonly fetch: typeof fetch;
  readonly cryptography: Pick<Crypto, "subtle">;
  onMessage(listener: (event: UpdateMessageEvent) => void): void;
  onActivate(listener: (event: LifetimeEvent) => void): void;
  onInstall(listener: (event: LifetimeEvent) => void): void;
  onFetch(listener: (event: FetchEventPort) => void): void;
}

export interface UpdateResult {
  readonly ok: boolean;
  readonly error?: string;
  readonly skipped?: boolean;
  readonly deleted?: number;
}

export interface WindowReply extends UpdateResult {
  readonly running?: { readonly packageId: string };
}

export const UPDATE_PROTOCOL = "mhc-update/v1";

export function record(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === "object"
    ? (value as Record<string, unknown>)
    : null;
}

export function packageIdentity(value: unknown): value is string {
  return typeof value === "string" && /^[a-f0-9]{64}$/.test(value);
}

export function inScope(url: URL, root: URL): boolean {
  return url.origin === root.origin && url.pathname.startsWith(root.pathname);
}
