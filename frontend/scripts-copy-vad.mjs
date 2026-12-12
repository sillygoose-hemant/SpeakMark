// Copies the Silero VAD model, its AudioWorklet and the ONNX Runtime wasm into public/vad/
// so they are served same-origin and cached by the service worker.
import { copyFileSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

const require = createRequire(import.meta.url);
const vadDir = join(dirname(require.resolve("@ricky0123/vad-web/package.json")), "dist");
const ortDir = join(dirname(require.resolve("onnxruntime-web")), "");
const out = join(import.meta.dirname, "public", "vad");
mkdirSync(out, { recursive: true });
for (const f of ["vad.worklet.bundle.min.js", "silero_vad_v5.onnx", "silero_vad_legacy.onnx"]) {
  copyFileSync(join(vadDir, f), join(out, f));
}
for (const f of ["ort-wasm-simd-threaded.wasm", "ort-wasm-simd-threaded.mjs"]) {
  copyFileSync(join(ortDir, f), join(out, f));
}
console.log("VAD assets copied to public/vad");
