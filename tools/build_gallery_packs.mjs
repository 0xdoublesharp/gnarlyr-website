import { firmwareRoot, firmwareUrl } from './site_source.mjs';
import { execFile } from 'node:child_process';
import { readFile } from 'node:fs/promises';
import { promisify } from 'node:util';
import { readManifestAssets } from '../site/studio/asset-io.js';
import { encodeTheme } from '../site/studio/gtheme-codec.js';

const git = promisify(execFile);
const screenSlots = new Set(['home', 'now_playing', 'list', 'splash']);
const newBases = new Set(['instrument', 'sleeve']);
const newSlot = /^(?:cassette_(?:shell|reel)|icon_turn|power)_/u;

async function buildPack(slug, read, manifest) {
  if ([manifest, ...manifest.assets].some(({ dither }) => dither && dither !== 'none')) {
    throw new Error(`${slug} uses dithering that Theme Studio does not support`);
  }
  const assets = await readManifestAssets(manifest, async (file) => new Blob([await read(file)]));
  const { bytes } = encodeTheme({ ...manifest, assets });
  const full = assets.filter(({ slot, tile }) => screenSlots.has(slot) && !tile);
  const screens = new Set(full.map(({ width, height }) => `${Math.max(width, height)}x${Math.min(width, height)}`));
  // docs/theme-format.md: 1.0 takes one panel per (slot, orientation, text size) and no power frames.
  const tuples = new Map();
  for (const { slot, orientation, text_size } of full) {
    const tuple = [slot, orientation, text_size].join(' ');
    tuples.set(tuple, (tuples.get(tuple) ?? 0) + 1);
  }
  const frames = assets.filter(({ slot }) => /^power_(?:on|off)_\d\d$/u.test(slot)).length;
  // Gnarlyr 1.0 refuses a pack with any of these.
  const newer = newBases.has(manifest.base) || [...screens].some((size) => size !== '480x222')
    || assets.some(({ slot }) => newSlot.test(slot));
  return { data: Buffer.from(bytes).toString('base64'), screens: [...screens].sort(), frames, newer,
    panels: Math.max(0, ...tuples.values()) };
}

async function editions(slug, motion) {
  if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/u.test(slug)) throw new Error('Invalid gallery theme ID');
  const folder = new URL(`examples/themes/${slug}/`, firmwareUrl);
  const read = (file) => readFile(new URL(file, folder));
  const manifest = JSON.parse(await read('theme.json'));
  const pack = await buildPack(slug, read, manifest);
  if (motion) {
    // 1.1 draws the tape itself in the theme's colors, so only a label listed in motion.json replaces it.
    const kept = manifest.assets.filter(({ slot }) => slot !== 'cassette_label');
    const extra = JSON.parse(await read('motion.json'));
    pack.motion = await buildPack(slug, read, {
      ...manifest, version: extra.version, assets: [...kept, ...extra.assets],
    });
  }
  return pack;
}

// A pack published earlier, rebuilt from the firmware commit that has its sources.
async function previous(revision, slug) {
  if (!/^[0-9a-f]{40}$/u.test(revision)) throw new Error('Invalid gallery revision');
  const read = async (file) => (await git('git', ['-C', firmwareRoot, 'show', `${revision}:examples/themes/${slug}/${file}`],
    { encoding: 'buffer', maxBuffer: 16 * 1024 * 1024 })).stdout;
  return buildPack(slug, read, JSON.parse(await read('theme.json')));
}

const packs = {};
for (const entry of process.argv.slice(2)) {
  const old = /^--previous=([0-9a-f]+):([a-z0-9-]+)$/u.exec(entry);
  if (old) {
    packs[old[2]] = await previous(old[1], old[2]);
    continue;
  }
  const optional = entry.startsWith('--optional=');
  const motion = entry.startsWith('--motion=');
  const slug = optional || motion ? entry.split('=')[1] : entry;
  try {
    packs[slug] = await editions(slug, motion);
  } catch (error) {
    if (!optional) throw error;
  }
}
process.stdout.write(JSON.stringify(packs));
