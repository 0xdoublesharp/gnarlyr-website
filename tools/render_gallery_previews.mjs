import { existsSync } from 'node:fs';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { firmwareRoot as defaultFirmwareRoot } from './site_source.mjs';
import { readManifestAssets } from '../site/studio/asset-io.js';
import { decodeTheme, encodeTheme } from '../site/studio/gtheme-codec.js';
import { loadTextSize, setFaceLoader } from '../site/studio/player-font.js';
import { renderPlayer, selectAsset } from '../site/studio/player-renderer.js';
import { decodePng, encodePng } from '../site/studio/png.js';

const repoRoot = resolve(fileURLToPath(new URL('../', import.meta.url)));
const defaultSiteDir = join(repoRoot, 'site');
const PREVIEW_DISPLAY = Object.freeze({ width: 480, height: 222 });
const PREVIEW_PREFIX = 'assets/themes/';
const SLUG_RE = /^[a-z0-9]+(?:-[a-z0-9]+)*$/u;

export function resolveFirmwareRoot(override) {
  if (override) return resolve(override);
  if (process.env.SITE_SOURCE_ROOT) return resolve(process.env.SITE_SOURCE_ROOT);
  if (process.env.FIRMWARE_ROOT) return resolve(process.env.FIRMWARE_ROOT);
  return defaultFirmwareRoot;
}

export async function extractCoreFont(firmwareDir) {
  const source = await readFile(join(firmwareDir, 'firmware/src/fonts/fonts.c'), 'utf8');
  const bitmapPart = source.split('INTER_REGULAR_16_BITMAP[] = {', 2)[1];
  const glyphsPart = source.split('INTER_REGULAR_16_GLYPHS[] = {', 2)[1];
  if (!bitmapPart || !glyphsPart) {
    throw new Error('Could not find INTER_REGULAR_16_BITMAP or INTER_REGULAR_16_GLYPHS in fonts.c');
  }
  const bitmapBlock = bitmapPart.split('};', 1)[0];
  const glyphsBlock = glyphsPart.split('};', 1)[0];
  const atlas = Uint8Array.from(
    bitmapBlock.matchAll(/0x([0-9A-Fa-f]{2})/g),
    ([, hex]) => parseInt(hex, 16),
  );
  const entries = Array.from(
    glyphsBlock.matchAll(/\{([-0-9, ]+)\}/g),
    ([, row]) => row.split(',').map((value) => Number(value.trim())),
  );
  const start = 8 + entries.length * 12;
  if (
    !entries.length ||
    entries.some((entry) => entry.length !== 7 || entry.some((n) => !Number.isInteger(n))) ||
    entries.some(([, offset, w, h]) => offset < 0 || offset + Math.ceil((w * h) / 2) > atlas.length)
  ) {
    throw new Error('Invalid firmware 16px base font');
  }
  const bytes = new Uint8Array(start + atlas.length);
  const view = new DataView(bytes.buffer);
  bytes.set([0x47, 0x46, 0x31, 0x36], 0); // "GF16"
  view.setUint32(4, entries.length, true);
  for (let i = 0; i < entries.length; i++) {
    const [code, offset, w, h, left, top, advance] = entries[i];
    const at = 8 + i * 12;
    view.setUint16(at, code, true);
    view.setUint8(at + 2, w);
    view.setUint8(at + 3, h);
    view.setInt8(at + 4, left);
    view.setInt8(at + 5, top);
    view.setUint8(at + 6, advance);
    view.setUint8(at + 7, 0);
    view.setUint32(at + 8, start + offset, true);
  }
  bytes.set(atlas, start);
  return bytes;
}

export async function loadStudioFonts(firmwareDir) {
  const coreFont = await extractCoreFont(firmwareDir);
  const packsDir = join(firmwareDir, 'firmware/src/fonts/packs');
  setFaceLoader(async (name) => {
    if (name === 'inter_regular_16_core') return coreFont;
    return readFile(join(packsDir, `${name}.bin`));
  });
  await loadTextSize(22);
}

export async function renderThemePreview(listing, firmwareDir) {
  const slug = listing.id;
  if (typeof slug !== 'string' || !SLUG_RE.test(slug)) {
    throw new Error(`Invalid gallery theme ID: ${slug}`);
  }
  const expectedSource = `studio/examples/${slug}/theme.json`;
  if (listing.source !== expectedSource) {
    throw new Error(`Theme ${slug} must reference ${expectedSource}`);
  }
  const folderPath = join(firmwareDir, 'examples/themes', slug);
  const folderUrl = pathToFileURL(folderPath + '/');
  let manifest = JSON.parse(await readFile(join(folderPath, 'theme.json'), 'utf8'));
  const motionPath = join(folderPath, 'motion.json');
  if (existsSync(motionPath)) {
    const extra = JSON.parse(await readFile(motionPath, 'utf8'));
    manifest = {
      ...manifest,
      version: extra.version,
      assets: [...manifest.assets, ...extra.assets],
    };
  }
  if ([manifest, ...manifest.assets].some(({ dither }) => dither && dither !== 'none')) {
    throw new Error(`${slug} uses dithering that Theme Studio does not support`);
  }
  const assets = await readManifestAssets(
    manifest,
    async (file) => new Blob([await readFile(new URL(file, folderUrl))]),
  );
  const { bytes } = encodeTheme({ ...manifest, assets });
  const model = decodeTheme(bytes);
  const albumArt = ['desktop-98', 'pocket-scope'].includes(slug)
    ? undefined
    : selectAsset(model.assets, 'splash', 'landscape', 'medium', PREVIEW_DISPLAY);
  const frame = renderPlayer(model, {
    screen: 'home',
    orientation: 'landscape',
    textSize: 'medium',
    albumArt,
    display: PREVIEW_DISPLAY,
    contrast: false,
  });
  const alpha = new Uint8Array(frame.pixels.length).fill(15);
  const blob = await encodePng({
    width: frame.width,
    height: frame.height,
    pixels: frame.pixels,
    alpha,
  });
  return {
    width: frame.width,
    height: frame.height,
    pixels: frame.pixels,
    pngBytes: new Uint8Array(await blob.arrayBuffer()),
  };
}

export function pixelsMatch(expected, actual) {
  if (
    expected.width !== actual.width ||
    expected.height !== actual.height ||
    expected.pixels.length !== actual.pixels.length
  ) {
    return false;
  }
  for (let i = 0; i < expected.pixels.length; i++) {
    if (expected.pixels[i] !== actual.pixels[i]) return false;
    if (actual.alpha && actual.alpha[i] !== 15) return false;
  }
  return true;
}

export async function runPreviewTool({
  siteDir = defaultSiteDir,
  firmwareDir = resolveFirmwareRoot(),
  write = false,
  check = false,
  outDir = null,
} = {}) {
  const catalogPath = join(siteDir, 'themes-catalog.json');
  const catalog = JSON.parse(await readFile(catalogPath, 'utf8'));
  const targets = catalog.themes.filter(
    (theme) => typeof theme.previewUrl === 'string' && theme.previewUrl.startsWith(PREVIEW_PREFIX),
  );
  await loadStudioFonts(firmwareDir);
  if (outDir) await mkdir(outDir, { recursive: true });

  const written = [];
  const checked = [];
  const failures = [];

  for (const theme of targets) {
    const expectedPreview = `${PREVIEW_PREFIX}${theme.id}.png`;
    if (theme.previewUrl !== expectedPreview) {
      throw new Error(`Theme ${theme.id} previewUrl must be ${expectedPreview}, got ${theme.previewUrl}`);
    }
    const rendered = await renderThemePreview(theme, firmwareDir);
    if (outDir) {
      await writeFile(join(outDir, `${theme.id}.png`), rendered.pngBytes);
    }
    const targetPath = join(siteDir, theme.previewUrl);
    if (write) {
      await mkdir(dirname(targetPath), { recursive: true });
      await writeFile(targetPath, rendered.pngBytes);
      written.push(theme.id);
    }
    if (check) {
      checked.push(theme.id);
      if (!existsSync(targetPath)) {
        failures.push({ id: theme.id, previewUrl: theme.previewUrl, reason: 'missing' });
        continue;
      }
      try {
        const existingBytes = await readFile(targetPath);
        const decoded = await decodePng(
          new Blob([existingBytes]),
          (w, h) => w === rendered.width && h === rendered.height,
          true,
        );
        if (!pixelsMatch(rendered, decoded)) {
          failures.push({ id: theme.id, previewUrl: theme.previewUrl, reason: 'pixel mismatch' });
        }
      } catch (error) {
        failures.push({ id: theme.id, previewUrl: theme.previewUrl, reason: `invalid PNG (${error.message})` });
      }
    }
  }

  return { count: targets.length, written, checked, failures };
}

function parseArgs(argv) {
  let write = false;
  let check = false;
  let outDir = null;
  let siteDir = defaultSiteDir;
  let firmwareOverride = null;

  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === '--write') write = true;
    else if (arg === '--check') check = true;
    else if (arg === '--out-dir') outDir = resolve(argv[++i] ?? '');
    else if (arg.startsWith('--out-dir=')) outDir = resolve(arg.slice('--out-dir='.length));
    else if (arg === '--site') siteDir = resolve(argv[++i] ?? '');
    else if (arg.startsWith('--site=')) siteDir = resolve(arg.slice('--site='.length));
    else if (arg === '--firmware') firmwareOverride = argv[++i] ?? '';
    else if (arg.startsWith('--firmware=')) firmwareOverride = arg.slice('--firmware='.length);
    else throw new Error(`Unknown option: ${arg}`);
  }
  if (!write && !check && !outDir) write = true;
  return { write, check, outDir, siteDir, firmwareDir: resolveFirmwareRoot(firmwareOverride) };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    const options = parseArgs(process.argv.slice(2));
    const result = await runPreviewTool(options);
    if (options.check && result.failures.length) {
      for (const failure of result.failures) {
        console.error(`${failure.id} (${failure.previewUrl}): ${failure.reason}`);
      }
      console.error(`${result.failures.length} of ${result.count} gallery theme previews are missing or out of date.`);
      process.exitCode = 1;
    } else {
      const action = options.check ? 'Verified' : options.write ? 'Rendered' : 'Exported';
      console.log(`${action} ${result.count} gallery theme previews.`);
    }
  } catch (error) {
    console.error(error?.message ?? error);
    process.exitCode = 1;
  }
}
