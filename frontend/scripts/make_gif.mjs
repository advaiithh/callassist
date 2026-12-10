// Build an animated GIF from the PNG frames that tests/e2e/escalation.spec.ts saves
// with CAPTURE_GIF=1. Usage: node scripts/make_gif.mjs <frames-dir> <out.gif>
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';

import gifenc from 'gifenc';
import pngjs from 'pngjs';

const { GIFEncoder, quantize, applyPalette } = gifenc;
const { PNG } = pngjs;

const [framesDir, outFile] = process.argv.slice(2);
if (!framesDir || !outFile) {
  console.error('Usage: node scripts/make_gif.mjs <frames-dir> <out.gif>');
  process.exit(2);
}

const frames = readdirSync(framesDir)
  .filter((name) => name.endsWith('.png'))
  .sort();
if (frames.length === 0) {
  console.error(`No PNG frames in ${framesDir}. Run the escalation test with CAPTURE_GIF=1.`);
  process.exit(1);
}

const gif = GIFEncoder();
for (const name of frames) {
  const image = PNG.sync.read(readFileSync(path.join(framesDir, name)));
  const palette = quantize(image.data, 256);
  gif.writeFrame(applyPalette(image.data, palette), image.width, image.height, {
    palette,
    delay: 1800,
  });
}
gif.finish();
writeFileSync(outFile, gif.bytes());
console.warn(`Wrote ${outFile} (${frames.length} frames).`);
