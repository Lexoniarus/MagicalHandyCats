/** Seal one coherent application cache; updates wait for old clients to close. */
import {createHash} from 'node:crypto';
import {readFile, readdir, writeFile} from 'node:fs/promises';
import {resolve, relative, sep} from 'node:path';
import {fetchVerified} from './cache-integrity.mjs';
const directory = resolve('dist');
async function files(root) {
  const result = [];
  for (const entry of await readdir(root, {withFileTypes: true})) {
    const path = resolve(root, entry.name);
    if (entry.isDirectory()) result.push(...await files(path));
    else if (entry.isFile() && !['sw.js', 'package-manifest.json'].includes(entry.name)) result.push(path);
  }
  return result;
}
const records = {};
for (const path of (await files(directory)).sort()) {
  const data = await readFile(path);
  records[relative(directory, path).split(sep).join('/')] = {
    size: data.length, sha256: createHash('sha256').update(data).digest('hex'),
  };
}
const identity = createHash('sha256').update(JSON.stringify(records)).digest('hex');
let build = {};
try {build = JSON.parse(await readFile(resolve(directory, 'build.json'), 'utf8'));} catch {}
const complete = !!records['runtime/pyodide.asm.wasm'] && !!records['python/cat.zip'] &&
  !!records['runtime-assets/manifest.json'];
await writeFile(resolve(directory, 'package-manifest.json'), JSON.stringify({
  product: 'magical-handy-cats', format: 1, complete, id: identity, ...build, files: records,
}, null, 2));
await writeFile(resolve(directory, 'sw.js'), `
const CACHE='mhc-app-${identity}';
const FILES=${JSON.stringify(records)};
const ROOT=new URL('./',self.location.href);
${fetchVerified.toString()}
self.addEventListener('install',event=>event.waitUntil((async()=>{
 const cache=await caches.open(CACHE);
 try {
  for(const [path,record] of Object.entries(FILES)){
   const url=new URL(path,ROOT).href;
   const response=await fetchVerified(url,record);
   await cache.put(url,response);
  }
 }catch(error){await caches.delete(CACHE);throw error;}
})()));
self.addEventListener('activate',event=>event.waitUntil((async()=>{
 for(const name of await caches.keys())if(name.startsWith('mhc-app-')&&name!==CACHE)await caches.delete(name);
 await self.clients.claim();
})()));
self.addEventListener('fetch',event=>{
 if(event.request.method!=='GET')return;
 const url=new URL(event.request.url);
 if(url.origin!==ROOT.origin||!url.pathname.startsWith(ROOT.pathname))return;
 const path=url.pathname.slice(ROOT.pathname.length)||'index.html';
 if(!(path in FILES))return;
 event.respondWith((async()=>{
  const cache=await caches.open(CACHE);
  const address=new URL(path,ROOT).href;
  const cached=await cache.match(address);
  if(cached)return cached;
  const response=await fetchVerified(address,FILES[path]);
  await cache.put(address,response.clone());
  return response;
 })());
});
`);
console.log(`Sealed ${Object.keys(records).length} files; complete runtime: ${complete}`);
