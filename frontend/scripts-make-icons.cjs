// Renders public/icon.svg to the PNG icons the PWA manifest needs (run once; PNGs are committed).
const { chromium } = require("@playwright/test");
const fs = require("node:fs");
const path = require("node:path");
(async () => {
  const svg = fs.readFileSync(path.join(__dirname, "public", "icon.svg"), "utf8");
  const browser = await chromium.launch();
  for (const size of [192, 512, 180]) {
    const page = await browser.newPage({ viewport: { width: size, height: size } });
    await page.setContent(`<html><body style="margin:0">${svg.replace("<svg ", `<svg width="${size}" height="${size}" `)}</body></html>`);
    const name = size === 180 ? "apple-touch-icon.png" : `icon-${size}.png`;
    await page.screenshot({ path: path.join(__dirname, "public", name), omitBackground: true });
    await page.close();
  }
  // Maskable: full-bleed background, artwork scaled into the safe zone.
  const maskable = svg
    .replace('rx="112"', 'rx="0"')
    .replace(/<path/, '<g transform="translate(256 256) scale(0.8) translate(-256 -256)"><path')
    .replace("</svg>", "</g></svg>");
  const page = await browser.newPage({ viewport: { width: 512, height: 512 } });
  await page.setContent(`<html><body style="margin:0">${maskable.replace("<svg ", '<svg width="512" height="512" ')}</body></html>`);
  await page.screenshot({ path: path.join(__dirname, "public", "icon-maskable-512.png") });
  await browser.close();
})();
