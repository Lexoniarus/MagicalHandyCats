import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {stripTypeScriptTypes} from 'node:module';
import {fetchVerified} from '../scripts/cache-integrity.mjs';
const sealed = {size: 3, sha256: createHash('sha256').update('old').digest('hex')};

test('an evicted cache entry accepts only the original sealed network bytes', async()=>{
  assert.equal(await (await fetchVerified('https://example.invalid/file',sealed,
    async()=>new Response('old'))).text(),'old');
  await assert.rejects(fetchVerified('https://example.invalid/file',sealed,
    async()=>new Response('new')),/Paketprüfung/);
  await assert.rejects(fetchVerified('https://example.invalid/file',sealed,
    async()=>new Response('old',{status:404})),/Unvollständiges/);
});

const source=readFileSync(new URL('../src/platforms/browser/WriterLease.ts',import.meta.url),'utf8');
const js=stripTypeScriptTypes(source,{mode:'transform'});
const {WriterLease}=await import(`data:text/javascript;base64,${Buffer.from(js).toString('base64')}`);

test('browsers without lifetime locks fail before any expiring writer lease is created',async()=>{
  const original=Object.getOwnPropertyDescriptor(globalThis,'navigator');
  Object.defineProperty(globalThis,'navigator',{value:{},configurable:true});
  try { await assert.rejects(new WriterLease().acquire(),/sichere Spielstandsperre/); }
  finally { if(original)Object.defineProperty(globalThis,'navigator',original);else delete globalThis.navigator; }
});

test('a writer keeps its browser lock while a delayed flush could still run',async()=>{
  const original=Object.getOwnPropertyDescriptor(globalThis,'navigator');
  let occupied=false;
  Object.defineProperty(globalThis,'navigator',{value:{locks:{request:async(_name,_options,callback)=>{
    if(occupied)return callback(null);
    occupied=true;
    try {return await callback({name:'mhc:writer'});} finally {occupied=false;}
  }}},configurable:true});
  try {
    const first=new WriterLease(); await first.acquire(); await first.assertHeld();
    await assert.rejects(new WriterLease().acquire(),/anderen Fenster/);
    assert.equal(occupied,true);
  } finally {if(original)Object.defineProperty(globalThis,'navigator',original);else delete globalThis.navigator;}
});

test('explicit writer release waits for the browser lock callback to exit',async()=>{
  const original=Object.getOwnPropertyDescriptor(globalThis,'navigator');
  let occupied=false;
  let finishRelease;
  Object.defineProperty(globalThis,'navigator',{value:{locks:{request:async(_name,_options,callback)=>{
    if(occupied)return callback(null);
    occupied=true;
    try {
      await callback({name:'mhc:writer'});
      await new Promise(resolve=>{finishRelease=resolve;});
    } finally {occupied=false;}
  }}},configurable:true});
  try {
    const first=new WriterLease();
    await first.acquire();
    let released=false;
    const done=first.release().then(()=>{released=true;});
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(first.held,false);
    assert.equal(occupied,true);
    assert.equal(released,false);
    await assert.rejects(first.assertHeld(),/nicht mehr gesperrt/);
    await assert.rejects(new WriterLease().acquire(),/anderen Fenster/);
    finishRelease();
    await done;
    assert.equal(occupied,false);
    assert.equal(released,true);
    await first.release();
  } finally {if(original)Object.defineProperty(globalThis,'navigator',original);else delete globalThis.navigator;}
});

const protocolSource=readFileSync(new URL('../src/platforms/browser/WorkerRequest.ts',import.meta.url),'utf8');
const {toBackendRequest}=await import(`data:text/javascript;base64,${Buffer.from(stripTypeScriptTypes(protocolSource,{mode:'transform'})).toString('base64')}`);
test('worker initialization strips browser-only inputs from the Python snapshot request',()=>{
  const request={protocol:'cat-room/v1',requestId:'boot',installationId:'installation',epoch:'worker',
    name:'initialize',args:{root:'https://example.invalid/MagicalHandyCats/'}};
  assert.deepEqual(toBackendRequest(request),{...request,name:'snapshot',args:{}});
  assert.equal(request.name,'initialize');
  assert.equal(toBackendRequest({...request,name:'settings'}).args,request.args);
});
