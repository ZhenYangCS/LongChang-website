let runtime = null, progress = '';
const listeners = new Set();
function report(message) {
  if (message === progress) return;
  progress = message;
  for (const listener of listeners) listener(message);
}
async function compile() {
  report('Loading interaction…');
  const response = await fetch(new URL('./vendor/mujoco/mujoco.wasm', import.meta.url), {signal:AbortSignal.timeout(30000)});
  if (!response.ok) throw Error('Physics download failed');
  let size = 0;
  const stream = response.body.pipeThrough(new TransformStream({
    transform(chunk, controller) {
      size += chunk.length;
      report(`Loading interaction… ${Math.min(99, Math.round(size / 10370402 * 100))}%`);
      controller.enqueue(chunk);
    },
  }));
  const binary = new Response(stream, {headers:{'Content-Type':'application/wasm'}});
  return typeof WebAssembly.compileStreaming === 'function'
    ? await WebAssembly.compileStreaming(binary)
    : await WebAssembly.compile(await binary.arrayBuffer());
}
async function load() {
  const [{default:loadMujoco}, module] = await Promise.all([
    import('./vendor/mujoco/mujoco.js'), compile(),
  ]);
  return new Promise((resolve, reject) => {
    loadMujoco({instantiateWasm(imports, receive) {
      WebAssembly.instantiate(module, imports).then(instance => receive(instance, module)).catch(reject);
      return {};
    }}).then(resolve, reject);
  });
}
export function getMujoco(status = () => {}) {
  listeners.add(status);
  if (progress) status(progress);
  if (!runtime) runtime = load().catch(error => { runtime = null; progress = ''; throw error; });
  return runtime.finally(() => listeners.delete(status));
}
