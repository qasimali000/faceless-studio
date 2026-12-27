// Renders each scene in a job file to its own silent video.  Usage: node render.mjs job.json
import { bundle } from "@remotion/bundler";
import { openBrowser, renderMedia, selectComposition } from "@remotion/renderer";
import { readFileSync, rmSync } from "node:fs";
import { fileURLToPath } from "node:url";

const job = JSON.parse(readFileSync(process.argv[2], "utf8"));
const serveUrl = await bundle({ entryPoint: fileURLToPath(new URL(job.entry ?? "./src/index.jsx", import.meta.url)) });
const chromiumOptions = { gl: job.gl ?? null };
const browser = await openBrowser("chrome", { chromiumOptions });
try {
  for (const { out, composition: id = "scene", ...inputProps } of job.scenes) {
    const composition = await selectComposition({ serveUrl, id, inputProps, puppeteerInstance: browser, chromiumOptions });
    await renderMedia({
      serveUrl, composition, inputProps, puppeteerInstance: browser, codec: "h264", crf: 17, muted: true,
      chromiumOptions, concurrency: job.concurrency ?? null, outputLocation: out, logLevel: "error",
    });
  }
} finally {
  await browser.close({ silent: true });
  rmSync(serveUrl, { recursive: true, force: true });
}
