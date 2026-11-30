/** Preserve native startup delivery while adding CI-only IDB fault injection. */
export const updateWorkerBootstrap = `
  let failUpdateFlush = false;
  let imported = false;
  const waiting = [];
  const originalPut = IDBObjectStore.prototype.put;
  IDBObjectStore.prototype.put = function(...args) {
    if (failUpdateFlush)
      throw new DOMException('CI injected IDB flush failure', 'QuotaExceededError');
    return originalPut.apply(this, args);
  };
  self.addEventListener('message', event => {
    if (event.data?.type === 'ci-update-flush-fault') {
      event.stopImmediatePropagation();
      failUpdateFlush = event.data.fail;
      return;
    }
    if (!imported) {
      event.stopImmediatePropagation();
      waiting.push(event);
    }
  });
  await import(__FIXTURE_WORKER_URL__);
  imported = true;
  for (const event of waiting.splice(0)) {
    self.dispatchEvent(new MessageEvent('message', {
      data: event.data,
      ports: event.ports,
      origin: event.origin,
      lastEventId: event.lastEventId,
    }));
  }
`;
