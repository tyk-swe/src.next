// Limit all browser state to the loopback test page and its random path.
function cookie() {
  const entry = 'xo' + location.hash.slice(1) + '=' + location.pathname.split('/').at(-2);
  const attributes = '; Path=' + location.pathname + '; SameSite=Strict';
  try {
    document.cookie = entry + attributes;
    return document.cookie.split('; ').includes(entry);
  } finally {
    document.cookie = entry + attributes + '; Max-Age=0';
  }
}

function requestResult(request) {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function database() {
  const name = location.pathname + location.hash;
  const open = indexedDB.open(name, 1);
  open.onupgradeneeded = () => open.result.createObjectStore('data');
  const db = await requestResult(open);
  try {
    const write = db.transaction('data', 'readwrite');
    await requestResult(write.objectStore('data').put('XoBrowser', 1));
    const read = db.transaction('data', 'readonly');
    return await requestResult(read.objectStore('data').get(1)) === 'XoBrowser';
  } finally {
    db.close();
    await requestResult(indexedDB.deleteDatabase(name));
  }
}

async function worker(timeoutMs) {
  const script = new Blob(['onmessage = e => postMessage(e.data * 2)'],
                          {type: 'text/javascript'});
  const url = URL.createObjectURL(script);
  let thread, timer;
  try {
    thread = new Worker(url);
    return await new Promise((resolve, reject) => {
      timer = setTimeout(reject, timeoutMs || 90000);
      thread.onmessage = e => resolve(e.data === 42);
      thread.onerror = reject;
      thread.postMessage(21);
    });
  } finally {
    clearTimeout(timer);
    thread?.terminate();
    URL.revokeObjectURL(url);
  }
}

async function wasm() {
  // (module (func (export "add") (param i32 i32) (result i32)
  //   local.get 0 local.get 1 i32.add))
  const bytes = new Uint8Array([
    0, 97, 115, 109, 1, 0, 0, 0, 1, 7, 1, 96, 2, 127, 127, 1, 127,
    3, 2, 1, 0, 7, 7, 1, 3, 97, 100, 100, 0, 0, 10, 9, 1, 7, 0, 32,
    0, 32, 1, 106, 11
  ]);
  const {instance} = await WebAssembly.instantiate(bytes);
  return instance.exports.add(100, 45) === 145;
}

export async function checkPlatform(check, timeoutMs) {
  for (const [name, probe] of [
    ['Cookie', cookie], ['IndexedDB', database],
    ['Web Worker', worker], ['WebAssembly', wasm]
  ]) {
    try { check(name, await probe(timeoutMs)); }
    catch (e) { check(name, false); }
  }
}
