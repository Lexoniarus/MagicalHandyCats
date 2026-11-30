import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {stripTypeScriptTypes} from 'node:module';

function moduleURL(path, imports = {}) {
  let source = stripTypeScriptTypes(readFileSync(new URL(path, import.meta.url), 'utf8'), {mode: 'transform'});
  for (const [name, target] of Object.entries(imports))
    source = source.replaceAll(`from "${name}"`, `from "${target}"`);
  return `data:text/javascript;base64,${Buffer.from(source).toString('base64')}`;
}
const lease = moduleURL('../src/platforms/browser/WriterLease.ts');
const startup = moduleURL('../src/bridge/StartupState.ts');
const clientURL = moduleURL('../src/bridge/CatRoomClient.ts', {
  '../platforms/browser/WriterLease': lease,
  './StartupState': startup,
});
const {CatRoomClient} = await import(clientURL);

function environment() {
  const originals = new Map();
  const events = [];
  let occupied = false;
  const set = (name, value) => {
    originals.set(name, Object.getOwnPropertyDescriptor(globalThis, name));
    Object.defineProperty(globalThis, name, {value, configurable: true});
  };
  const storage = new Map();
  set('localStorage', {getItem: key => storage.get(key) ?? null,
    setItem: (key, value) => storage.set(key, value), removeItem: key => storage.delete(key)});
  set('window', new EventTarget());
  set('document', Object.assign(new EventTarget(), {hidden: false}));
  set('navigator', {locks: {request: async (_name, _options, callback) => {
    if (occupied) return callback(null);
    occupied = true;
    events.push('lease-acquired');
    try { return await callback({name: 'mhc:writer'}); }
    finally { occupied = false; events.push('lease-released'); }
  }}});
  const worker = {
    onmessage: null, onerror: null, onmessageerror: null,
    held: new Map(), holds: new Set(), requests: [], initialReply: {},
    postMessage(request) {
      events.push(request.name);
      this.requests.push(request);
      if (this.holds.has(request.name)) this.held.set(request.name, request);
      else queueMicrotask(() => this.answer(request,
        request.name === 'initialize' ? this.initialReply : {}));
    },
    answer(requestOrName, override = {}) {
      const request = typeof requestOrName === 'string' ? this.held.get(requestOrName) : requestOrName;
      assert.ok(request, 'The reply must belong to a real pending client request');
      this.held.delete(request.name);
      this.onmessage?.({data: {protocol: 'cat-room/v1', requestId: request.requestId,
        ok: true, saved: true, outcome: 'ok',
        snapshot: {durability: {phase: 'ready'}}, ...override}});
    },
    terminate() { events.push('worker-terminated'); },
  };
  return {events, worker, occupied: () => occupied,
    client: (timeout = 1000) => new CatRoomClient({createWorker: () => worker,
      runtimeRoot: () => 'https://example.invalid/MagicalHandyCats/', startupTimeoutMilliseconds: timeout}),
    dispose() {
      for (const [name, descriptor] of originals)
        if (descriptor) Object.defineProperty(globalThis, name, descriptor);
        else delete globalThis[name];
    },
  };
}
const settled = () => new Promise(resolve => setImmediate(resolve));

test('update shutdown drains admitted intents and releases only after saved suspension', async () => {
  const env = environment();
  try {
    const client = env.client();
    await client.start();
    env.worker.holds.add('care');
    env.worker.holds.add('suspend');
    const care = client.command('care', {action: 'talk'});
    const shutdown = client.shutdownForUpdate();
    await settled();
    await assert.rejects(client.command('settings'), /Update angehalten/);
    assert.equal(env.worker.held.has('care'), true);
    assert.equal(env.events.includes('suspend'), false);
    assert.equal(env.occupied(), true);
    env.worker.answer('care');
    await care;
    await settled();
    assert.equal(env.worker.held.has('suspend'), true);
    assert.equal(env.events.includes('worker-terminated'), false);
    assert.equal(env.occupied(), true);
    env.worker.answer('suspend');
    await shutdown;
    assert.equal(env.occupied(), false);
    assert.ok(env.events.indexOf('suspend') < env.events.indexOf('worker-terminated'));
    assert.ok(env.events.indexOf('worker-terminated') < env.events.indexOf('lease-released'));
    await client.shutdownForUpdate();
    assert.equal(env.events.filter(value => value === 'suspend').length, 1);
  } finally { env.dispose(); }
});

test('a failed final flush keeps the worker and writer until explicit save retry succeeds', async () => {
  const env = environment();
  try {
    const client = env.client();
    await client.start();
    env.worker.holds.add('suspend');
    const shutdown = client.shutdownForUpdate();
    await settled();
    env.worker.answer('suspend', {ok: false, saved: false, outcome: 'persistence_pending',
      error: 'quota', snapshot: {durability: {phase: 'browser_flush_pending'}}});
    await assert.rejects(shutdown, /quota/);
    assert.equal(env.events.includes('worker-terminated'), false);
    assert.equal(env.occupied(), true);
    await client.retry();
    env.worker.holds.delete('suspend');
    await client.shutdownForUpdate();
    assert.equal(env.occupied(), false);
    assert.equal(env.events.filter(value => value === 'worker-terminated').length, 1);
  } finally { env.dispose(); }
});

test('a stalled startup reports its last phase and retains the writer fence', async () => {
  const env = environment();
  try {
    const client = env.client(25);
    const states = [];
    client.subscribeStartup(state => states.push(state));
    env.worker.holds.add('initialize');
    const start = client.start();
    await settled();
    env.worker.onmessage({data: {protocol: 'cat-startup/v1', phase: 'restoring-save'}});
    await assert.rejects(start, /Start dauert zu lange.*Spielstand wird geöffnet/s);
    assert.equal(states.at(-1).phase, 'error');
    assert.equal(env.occupied(), true);
    await assert.rejects(client.shutdownForUpdate(), /Start dauert zu lange/);
    assert.equal(env.events.includes('worker-terminated'), false);
  } finally { env.dispose(); }
});

test('initial state is not ready until the worker confirms browser persistence', async () => {
  const env = environment();
  try {
    const client = env.client();
    const states = [];
    client.subscribeStartup(state => states.push(state));
    env.worker.initialReply = {saved: false,
      snapshot: {durability: {phase: 'browser_flush_pending'}}};
    await assert.rejects(client.start(), /Start fehlgeschlagen/);
    assert.equal(states.some(state => state.phase === 'ready'), false);
    assert.equal(states.at(-1).phase, 'error');
    assert.equal(env.occupied(), true);
    await assert.rejects(client.shutdownForUpdate());
  } finally { env.dispose(); }
});

test('a worker message failure ends startup instead of leaving an endless loader', async () => {
  const env = environment();
  try {
    const client = env.client();
    env.worker.holds.add('initialize');
    const start = client.start();
    await settled();
    env.worker.onmessageerror();
    await assert.rejects(start, /Sitzung wurde unterbrochen/);
    assert.equal(env.occupied(), true);
  } finally { env.dispose(); }
});

test('a stalled startup reconciliation times out without losing its request journal', async () => {
  const env = environment();
  try {
    const pending = JSON.stringify({requestId: 'prior-action', installationId: 'installed'});
    localStorage.setItem('mhc:pending', pending);
    const client = env.client(25);
    const states = [];
    client.subscribeStartup(state => states.push(state));
    env.worker.holds.add('reconcile');
    await assert.rejects(client.start(), /Start dauert zu lange.*Vorgang wird geprüft/s);
    assert.equal(states.at(-1).phase, 'error');
    assert.equal(states.some(state => state.phase === 'ready'), false);
    assert.equal(client.pendingStartupRecovery, true);
    assert.equal(localStorage.getItem('mhc:pending'), pending);
    assert.equal(env.occupied(), true);
    await assert.rejects(client.shutdownForUpdate());
    assert.equal(env.events.includes('worker-terminated'), false);
  } finally { env.dispose(); }
});
