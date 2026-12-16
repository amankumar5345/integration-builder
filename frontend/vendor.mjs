// Copies the runtime libraries and fonts into app/static/vendor so the app works offline with no Node.
import { cpSync, mkdirSync } from "node:fs";
const out = "../app/static/vendor";
mkdirSync(`${out}/fonts`, { recursive: true });
const files = {
  "node_modules/gsap/dist/gsap.min.js": "gsap.min.js",
  "node_modules/gsap/dist/ScrollTrigger.min.js": "ScrollTrigger.min.js",
  "node_modules/lenis/dist/lenis.min.js": "lenis.min.js",
  "node_modules/lenis/dist/lenis.css": "lenis.css",
  "node_modules/@fontsource-variable/inter/files/inter-latin-wght-normal.woff2": "fonts/inter.woff2",
  "node_modules/@fontsource-variable/space-grotesk/files/space-grotesk-latin-wght-normal.woff2": "fonts/space-grotesk.woff2",
  "node_modules/@fontsource-variable/jetbrains-mono/files/jetbrains-mono-latin-wght-normal.woff2": "fonts/jetbrains-mono.woff2",
};
for (const [src, dst] of Object.entries(files)) cpSync(src, `${out}/${dst}`);

// Lucide icons (ISC licence) -> one small JS map, inlined as SVG at runtime
import { readFileSync, writeFileSync } from "node:fs";
const ICONS = ["sparkles", "plug-zap", "layout-grid", "scroll-text", "settings-2", "sun", "moon", "file-search", "shield-check",
  "flask-conical", "wand-sparkles", "user-check", "rocket", "chart-no-axes-combined", "arrow-right", "download", "refresh-cw",
  "play", "check", "x", "triangle-alert", "key-round", "boxes", "radar", "workflow", "badge-dollar-sign", "gauge"];
const map = {};
for (const n of ICONS) {
  const svg = readFileSync(`node_modules/lucide-static/icons/${n}.svg`, "utf8");
  map[n] = svg.replace(/<!--.*?-->/gs, "").replace(/\s*\n\s*/g, " ").replace(/class="[^"]*"/, 'class="ico" aria-hidden="true"')
    .replace(/width="24"/, 'width="1em"').replace(/height="24"/, 'height="1em"').trim();
}
writeFileSync(`${out}/icons.js`, "/* Lucide icons, ISC licence: https://lucide.dev */\nwindow.ICONS=" + JSON.stringify(map) + ";\n");
console.log("icons", ICONS.length);
console.log("vendored", Object.keys(files).length, "files");
