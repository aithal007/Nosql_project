// Renders Excalidraw scenes headlessly: <name>.skel.json (element skeletons) -> <name>.excalidraw + <name>.png (2x).
// Usage: node render.cjs <skeleton_dir> <out_dir>   (needs `npm i puppeteer-core` and Microsoft Edge or Chrome)
// Excalidraw 0.18.0 is loaded as an ES module from esm.sh; its fonts (Excalifont, Cascadia) come from the same CDN.
const fs = require("fs");
const path = require("path");
const puppeteer = require("puppeteer-core");

const BROWSERS = [
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "/usr/bin/chromium", "/usr/bin/google-chrome",
];
const VERSION = "0.18.0";
const PAGE = `<!doctype html><html><head><meta charset="utf-8">
<script>window.EXCALIDRAW_ASSET_PATH = "https://esm.sh/@excalidraw/excalidraw@${VERSION}/dist/prod/";</script>
<script type="module">
  import * as L from "https://esm.sh/@excalidraw/excalidraw@${VERSION}?deps=react@18.3.1,react-dom@18.3.1";
  window.ExcalidrawLib = L;
  window.libReady = true;
</script></head><body></body></html>`;

(async () => {
  const [inDir, outDir] = process.argv.slice(2);
  const exe = BROWSERS.find((p) => fs.existsSync(p));
  const browser = await puppeteer.launch({ executablePath: exe, headless: true });
  const page = await browser.newPage();
  page.on("pageerror", (e) => console.error("page error:", e.message));
  await page.setContent(PAGE, { waitUntil: "networkidle0" });
  await page.waitForFunction("window.libReady === true", { timeout: 120000 });
  for (const f of fs.readdirSync(inDir).filter((n) => n.endsWith(".skel.json")).sort()) {
    const scene = JSON.parse(fs.readFileSync(path.join(inDir, f), "utf8"));
    const out = await page.evaluate(async (scene) => {
      const L = window.ExcalidrawLib;
      const appState = { exportBackground: true, viewBackgroundColor: scene.background, exportWithDarkMode: false };
      // 1) load every font the scene uses (an export of the raw text triggers Excalidraw's font loader),
      //    so that text is measured with the real glyphs in step 2
      const probe = L.convertToExcalidrawElements(scene.elements.filter((e) => e.type === "text"));
      await L.exportToBlob({ elements: probe, appState, files: {}, mimeType: "image/png" });
      await document.fonts.ready;
      // 2) build the scene, then centre free text on (cx, cy) once its real size is known
      let els = L.convertToExcalidrawElements(scene.elements, { regenerateIds: false });
      els = els.map((e) => {
        const c = e.customData || {};
        if (c.cx === undefined && c.cy === undefined && c.right === undefined) return e;
        const n = { ...e };
        if (c.cx !== undefined) n.x = c.cx - e.width / 2;
        if (c.right !== undefined) n.x = c.right - e.width;
        if (c.cy !== undefined) n.y = c.cy - e.height / 2;
        delete n.customData;
        return n;
      });
      const blob = await L.exportToBlob({
        elements: els, appState, files: {}, exportPadding: scene.padding || 24, mimeType: "image/png",
        getDimensions: (w, h) => ({ width: w * 2, height: h * 2, scale: 2 }),
      });
      const b64 = await new Promise((r) => { const fr = new FileReader(); fr.onload = () => r(fr.result.split(",")[1]); fr.readAsDataURL(blob); });
      const json = L.serializeAsJSON(els, { viewBackgroundColor: scene.background, gridSize: null }, {}, "local");
      const fams = [...new Set([...document.fonts].filter((ff) => ff.status === "loaded").map((ff) => ff.family))];
      return { b64, json, fams };
    }, scene);
    const base = f.replace(".skel.json", "");
    fs.writeFileSync(path.join(outDir, base + ".excalidraw"), out.json);
    fs.writeFileSync(path.join(outDir, base + ".png"), Buffer.from(out.b64, "base64"));
    console.log("rendered", base, "fonts:", out.fams.join(", "));
  }
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
