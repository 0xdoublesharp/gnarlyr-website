import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { existsSync } from 'node:fs';
import { copyFile, mkdir, mkdtemp, readFile, rm, unlink, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';
import {
  extractCoreFont,
  loadStudioFonts,
  pixelsMatch,
  renderThemePreview,
  resolveFirmwareRoot,
  runPreviewTool,
} from '../tools/render_gallery_previews.mjs';
import {
  canFallbackToRepository,
  fetchCatalog,
  filterDeployedThemes,
} from '../site/studio/catalog.js';
import { drawText, loadFace, loadTextSize, parseFace, setFaceLoader, textRun } from '../site/studio/player-font.js';
import { renderPlayer } from '../site/studio/player-renderer.js';
import { decodePng, encodePng } from '../site/studio/png.js';

const run = promisify(execFile);
const repoRoot = resolve(fileURLToPath(new URL('../', import.meta.url)));
const siteDir = join(repoRoot, 'site');
const toolPath = join(repoRoot, 'tools/render_gallery_previews.mjs');
const firmwareDir = resolveFirmwareRoot();
const scratchBase = '/Volumes/Scratch/gnarlyr-website/tmp';

async function makeTempDir(prefix) {
  assert.ok(existsSync('/Volumes/Scratch'), 'Mount /Volumes/Scratch before running preview tests');
  await mkdir(scratchBase, { recursive: true });
  return mkdtemp(join(scratchBase, prefix));
}

function makeCoreFace(entries) {
  const start = 8 + entries.length * 12;
  const bitmaps = entries.map(({ bitmap }) => bitmap);
  const totalBitmap = bitmaps.reduce((sum, bytes) => sum + bytes.length, 0);
  const out = new Uint8Array(start + totalBitmap);
  const view = new DataView(out.buffer);
  out.set([0x47, 0x46, 0x31, 0x36], 0); // "GF16"
  view.setUint32(4, entries.length, true);
  let cursor = start;
  entries.forEach(({ code, width, height, left = 0, top = height, advance = width + 1, bitmap }, index) => {
    const at = 8 + index * 12;
    view.setUint16(at, code, true);
    view.setUint8(at + 2, width);
    view.setUint8(at + 3, height);
    view.setInt8(at + 4, left);
    view.setInt8(at + 5, top);
    view.setUint8(at + 6, advance);
    view.setUint8(at + 7, 0);
    view.setUint32(at + 8, cursor, true);
    out.set(bitmap, cursor);
    cursor += bitmap.length;
  });
  return out;
}

test('extractCoreFont matches GF16 header and loads firmware fonts deterministically', async (t) => {
  t.after(() => setFaceLoader(null));
  const core = await extractCoreFont(firmwareDir);
  const view = new DataView(core.buffer, core.byteOffset, core.byteLength);
  assert.equal(view.getUint32(0, true), 0x36314647);
  assert.ok(view.getUint32(4, true) > 50);

  await loadStudioFonts(firmwareDir);
  const catalog = JSON.parse(await readFile(join(siteDir, 'themes-catalog.json'), 'utf8'));
  const gnaramp = catalog.themes.find((theme) => theme.id === 'gnaramp');
  assert.ok(gnaramp);

  const first = await renderThemePreview(gnaramp, firmwareDir);
  const second = await renderThemePreview(gnaramp, firmwareDir);
  assert.equal(first.width, 480);
  assert.equal(first.height, 222);
  assert.deepEqual(first.pixels, second.pixels);
  assert.deepEqual(first.pngBytes, second.pngBytes);

  const decoded = await decodePng(
    new Blob([first.pngBytes]),
    (w, h) => w === 480 && h === 222,
    true,
  );
  assert.equal(pixelsMatch(first, decoded), true);
  assert.ok(decoded.alpha.every((a) => a === 15));
});

test('render_gallery_previews.mjs --check passes on committed previews and exports candidate PNGs', async () => {
  const work = await makeTempDir('gallery-preview-check-');
  const outDir = join(work, 'out');
  try {
    const { stdout } = await run(process.execPath, [
      toolPath,
      '--check',
      '--out-dir',
      outDir,
      '--firmware',
      firmwareDir,
    ], {
      cwd: repoRoot,
      env: { ...process.env, TMPDIR: work },
    });
    assert.match(stdout, /Verified 28 gallery theme previews\./);
    assert.equal(existsSync(join(outDir, 'gnaramp.png')), true);
    assert.equal(existsSync(join(outDir, 'dcc.png')), true);
    assert.equal(existsSync(join(outDir, 'pocket-scope.png')), true);
  } finally {
    await rm(work, { recursive: true, force: true });
  }
});

test('render_gallery_previews.mjs --check fails cleanly when a preview is missing or pixel-mismatched', async () => {
  const work = await makeTempDir('gallery-preview-fail-');
  const tempSite = join(work, 'site');
  const tempThemes = join(tempSite, 'assets/themes');
  const outDir = join(work, 'candidates');
  try {
    await mkdir(tempThemes, { recursive: true });
    const fullCatalog = JSON.parse(await readFile(join(siteDir, 'themes-catalog.json'), 'utf8'));
    const subset = fullCatalog.themes.filter((theme) => ['gnaramp', 'dcc'].includes(theme.id));
    await writeFile(
      join(tempSite, 'themes-catalog.json'),
      JSON.stringify({ ...fullCatalog, themes: subset }, null, 2),
    );
    for (const theme of subset) {
      await copyFile(join(siteDir, theme.previewUrl), join(tempSite, theme.previewUrl));
    }

    // Baseline check passes on the subset.
    const clean = await runPreviewTool({ siteDir: tempSite, firmwareDir, check: true });
    assert.deepEqual(clean.failures, []);

    // Missing preview fails cleanly and still writes candidate PNGs to --out-dir.
    await unlink(join(tempThemes, 'gnaramp.png'));
    // Mutate one pixel in dcc.png so it fails with pixel mismatch.
    const dccDecoded = await decodePng(
      new Blob([await readFile(join(tempThemes, 'dcc.png'))]),
      (w, h) => w === 480 && h === 222,
      true,
    );
    dccDecoded.pixels[0] ^= 0xffff;
    const mutated = await encodePng(dccDecoded);
    await writeFile(join(tempThemes, 'dcc.png'), new Uint8Array(await mutated.arrayBuffer()));

    await assert.rejects(
      run(process.execPath, [
        toolPath,
        '--check',
        '--site',
        tempSite,
        '--firmware',
        firmwareDir,
        '--out-dir',
        outDir,
      ], {
        cwd: repoRoot,
        env: { ...process.env, TMPDIR: work },
      }),
      (error) => {
        assert.equal(error.code, 1);
        assert.match(error.stderr, /gnaramp \(assets\/themes\/gnaramp\.png\): missing/);
        assert.match(error.stderr, /dcc \(assets\/themes\/dcc\.png\): pixel mismatch/);
        return true;
      },
    );
    // Candidates are exported even when --check exits non-zero.
    assert.equal(existsSync(join(outDir, 'gnaramp.png')), true);
    assert.equal(existsSync(join(outDir, 'dcc.png')), true);
  } finally {
    await rm(work, { recursive: true, force: true });
  }
});

test('DAP Neo portrait Now Playing uses real 18px title glyphs from a cold medium or large preview', async (t) => {
  t.after(() => setFaceLoader(null));
  const core = await extractCoreFont(firmwareDir);
  const face = name => name === 'inter_regular_16_core' ? core :
    readFile(join(firmwareDir, 'firmware/src/fonts/packs', name + '.bin'));
  const glyphs = parseFace(await face('inter_semibold_18'));
  const title = 'Wide Mix';
  const expected = [...title].reduce((width, letter) => width + glyphs.get(letter.codePointAt(0)).advance, 0);
  for (const [textSize, size] of [['medium', 22], ['large', 26]]) {
    setFaceLoader(face);
    await loadTextSize(size);
    const frame = renderPlayer({ palette: new Uint16Array(20) }, {
      display: { width: 320, height: 240 }, orientation: 'portrait', screen: 'now_playing', textSize, title,
    });
    assert.equal(frame.labels.find(label => label.value === title).width, expected, textSize);
  }
});

test('player-font.js maps U+1F508 speaker emoji to U+E001 with fallback to ?', async (t) => {
  t.after(() => setFaceLoader(null));

  const speakerFace = makeCoreFace([
    { code: 0x003f, width: 2, height: 2, advance: 5, bitmap: Uint8Array.of(0x11, 0x11) }, // '?'
    { code: 0xe001, width: 2, height: 2, advance: 11, bitmap: Uint8Array.of(0xff, 0xff) }, // PUA speaker
  ]);
  const emptyFace = makeCoreFace([
    { code: 0x003f, width: 2, height: 2, advance: 5, bitmap: Uint8Array.of(0x11, 0x11) },
  ]);

  setFaceLoader(async (name) => (name === 'inter_regular_16_core' ? speakerFace : emptyFace));
  await loadFace(16, false);

  const area = { x: 0, y: 0, width: 64, height: 20 };
  const aliased = textRun('🔈', area, 16, false, 'left');
  assert.equal(aliased.width, 11);
  assert.equal(aliased.glyphFor('🔈').advance, 11);
  assert.deepEqual([...aliased.glyphFor('🔈').bitmap], [0xff, 0xff]);

  const drawn = [];
  const surface = {
    pixel(x, y, ink, alpha) { drawn.push([x, y, ink, alpha]); },
    frame() { throw new Error('Should not draw missing-glyph box when alias exists'); },
  };
  drawText(surface, area, 0xffff, aliased);
  assert.equal(drawn.length, 4);
  assert.ok(drawn.every(([, , , alpha]) => alpha === 15));

  // Without 0xE001 in the loaded face, U+1F508 falls back to '?'.
  setFaceLoader(async () => emptyFace);
  await loadFace(16, false);
  const fallback = textRun('🔈', area, 16, false, 'left');
  assert.equal(fallback.width, 5);
  assert.equal(fallback.glyphFor('🔈').advance, 5);
});

test('catalog live-listing safety blocks GitHub main fallback on production and filters unverified packs', async (t) => {
  assert.equal(canFallbackToRepository(new URL('https://gnarlyr.com/')), false);
  assert.equal(canFallbackToRepository(new URL('https://preview.gnarlyr.com/')), false);
  assert.equal(canFallbackToRepository(new URL('http://localhost:8000/')), true);
  assert.equal(canFallbackToRepository(new URL('http://127.0.0.1:4173/')), true);
  assert.equal(canFallbackToRepository(new URL('http://[::1]:4173/')), true);
  assert.equal(canFallbackToRepository(new URL('file:///tmp/site/')), true);

  const fixture = JSON.parse(await readFile(join(siteDir, 'themes-catalog.json'), 'utf8'));
  const requests = [];
  t.mock.method(globalThis, 'fetch', async (url) => {
    requests.push(String(url));
    if (String(url).includes('raw.githubusercontent.com')) {
      return Response.json(fixture);
    }
    return new Response(null, { status: 503 });
  });

  // Production must fail closed instead of silently serving GitHub main.
  await assert.rejects(
    fetchCatalog({ baseUrl: 'https://gnarlyr.com/' }),
    /unavailable/i,
  );
  assert.deepEqual(requests, ['https://gnarlyr.com/themes-catalog.json']);

  // Local dev preview still falls back to GitHub main when local catalog is absent.
  requests.length = 0;
  const localCatalog = await fetchCatalog({ baseUrl: 'http://127.0.0.1:8080/' });
  assert.equal(localCatalog.fromRepository, true);
  assert.equal(requests.length, 2);
  assert.equal(requests[0], 'http://127.0.0.1:8080/themes-catalog.json');
  assert.match(requests[1], /raw\.githubusercontent\.com\/0xdoublesharp\/gnarlyr-website\/main\/site\/themes-catalog\.json$/);

  // Deployed compatibility filtering keeps verified packs and external releases, drops unpublished site packs.
  const deployed = {
    ['1'.repeat(64)]: { screens: ['480x222'], players: ['echo'], editions: [] },
  };
  const themes = [
    { id: 'published-site', sha256: '1'.repeat(64), downloadUrl: 'https://gnarlyr.com/studio/packs/published-site-1.0.0.gtheme' },
    { id: 'unpublished-site', sha256: '2'.repeat(64), downloadUrl: 'https://gnarlyr.com/studio/packs/unpublished-site-1.0.0.gtheme' },
    { id: 'release-pack', sha256: '3'.repeat(64), downloadUrl: 'https://github.com/0xdoublesharp/gnarlyr/releases/download/v1.0.1/release.gtheme' },
  ];

  // Without theme-compatibility.json (local raw checkout), all themes remain visible.
  assert.deepEqual(filterDeployedThemes(themes, null).map((item) => item.id), [
    'published-site', 'unpublished-site', 'release-pack',
  ]);
  // With deployed theme-compatibility.json, unbuilt /studio/packs/ entries are hidden.
  assert.deepEqual(
    filterDeployedThemes(themes, deployed, { fromRepository: false, baseUrl: 'https://gnarlyr.com/' }).map((item) => item.id),
    ['published-site', 'release-pack'],
  );
  // Repository fallback against a deployed compatibility map only shows verified entries.
  assert.deepEqual(
    filterDeployedThemes(themes, deployed, { fromRepository: true, baseUrl: 'https://gnarlyr.com/' }).map((item) => item.id),
    ['published-site'],
  );
});
