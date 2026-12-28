import { readPalette } from './gtheme-codec.js';

const siteRoot = new URL('../', import.meta.url);
// The same public feed used by Gnarlyr Deck’s Theme Gallery.
const repository = 'https://raw.githubusercontent.com/0xdoublesharp/gnarlyr-website/main/';
const firmware = 'https://raw.githubusercontent.com/0xdoublesharp/gnarlyr/main/';
const repositoryCatalog = new URL('site/themes-catalog.json', repository);
const publishedCatalog = new URL('themes-catalog.json', siteRoot);
const isLocalPreview = (base = siteRoot) => ['localhost', '127.0.0.1', '[::1]'].includes(base.hostname);
export const canFallbackToRepository = (base = siteRoot) => base.protocol === 'file:' || isLocalPreview(base);
const slug = /^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$/u;
const releasePack = /^\/0xdoublesharp\/gnarlyr\/releases\/download\/[^/%]+\/[^/%]+\.gtheme$/u;
let catalog;

function parseUrl(value, base) {
  if (typeof value !== 'string' || !value.trim()) return;
  try {
    const url = new URL(/^\/(?!\/)/u.test(value) ? `.${value}` : value, base);
    if (!url.username && !url.password && !url.hash) return url;
  } catch {
    return;
  }
}

function siteAsset(url, base = siteRoot) {
  return url && (url.origin === 'https://gnarlyr.com' ||
    url.href.startsWith(base.href) ||
    (url.href.startsWith(repository) && !/%(?:2f|5c|25)/iu.test(url.pathname)));
}

function isSitePackUrl(value, base = siteRoot) {
  if (typeof value !== 'string') return false;
  try {
    const url = new URL(value);
    return url.pathname.startsWith('/studio/packs/') &&
      (url.origin === 'https://gnarlyr.com' || url.href.startsWith(base.href));
  } catch {
    return false;
  }
}

export function filterDeployedThemes(themes, compatibility, { fromRepository = false, baseUrl } = {}) {
  if (!compatibility || typeof compatibility !== 'object') return themes;
  const base = baseUrl ? new URL(baseUrl) : siteRoot;
  return themes.filter((theme) => {
    const verified = typeof theme.sha256 === 'string' && Object.hasOwn(compatibility, theme.sha256);
    if (fromRepository) return verified;
    return isSitePackUrl(theme.downloadUrl, base) ? verified : true;
  });
}

async function readCatalog(url, base = siteRoot) {
  const response = await fetch(url, { credentials: 'omit', signal: AbortSignal.timeout?.(8000) });
  if (!response.ok) throw new Error('The theme gallery is unavailable.');
  const data = await response.json();
  if (data?.version !== 1 || !Array.isArray(data.themes) || !Array.isArray(data.creators)) {
    throw new Error('Unknown theme gallery format.');
  }
  const fromRepository = url === repositoryCatalog;
  const ids = new Set();
  const themes = data.themes.map((theme) => {
    if (typeof theme?.id !== 'string' || !slug.test(theme.id) || ids.has(theme.id) ||
      typeof theme.name !== 'string' || typeof theme.licence !== 'string' ||
      typeof theme.creator !== 'string' || !slug.test(theme.creator)) {
      throw new Error('Invalid theme gallery listing.');
    }
    ids.add(theme.id);
    const preview = parseUrl(theme.previewUrl, url);
    const pack = parseUrl(theme.downloadUrl, url);
    const downloadable = typeof theme.sha256 === 'string' && /^[\da-f]{64}$/u.test(theme.sha256) &&
      pack?.pathname.endsWith('.gtheme') && (siteAsset(pack, base) ||
        (pack.origin === 'https://github.com' && releasePack.test(pack.pathname) && !pack.search));
    const publishedSource = `studio/examples/${theme.id}/theme.json`;
    const manifestUrl = theme.source === publishedSource
      ? new URL(fromRepository ? `examples/themes/${theme.id}/theme.json` : publishedSource,
        fromRepository ? firmware : base).href
      : undefined;
    const localPack = isLocalPreview(base) && !fromRepository && pack?.origin === 'https://gnarlyr.com' &&
      pack.pathname.startsWith('/studio/packs/');
    return { ...theme, previewUrl: siteAsset(preview, base) ? preview.href : undefined,
      downloadUrl: downloadable ? (localPack ? new URL(pack.pathname, base) : pack).href : undefined, manifestUrl };
  });
  const creators = data.creators.map((creator) => {
    if (typeof creator?.handle !== 'string' || !slug.test(creator.handle) || typeof creator.name !== 'string') {
      throw new Error('Invalid theme creator.');
    }
    const website = parseUrl(creator.url);
    return { ...creator, url: website?.protocol === 'https:' ? website.href : undefined };
  });
  return { ...data, themes, creators, fromRepository };
}

export function fetchCatalog(options) {
  const base = options?.baseUrl ? new URL(options.baseUrl) : siteRoot;
  const target = base === siteRoot ? publishedCatalog : new URL('themes-catalog.json', base);
  const load = () => readCatalog(target, base)
    .catch((error) => {
      if (!canFallbackToRepository(base)) throw error;
      return readCatalog(repositoryCatalog, base);
    })
    .catch(() => {
      if (!options?.baseUrl) catalog = undefined;
      throw new Error('The theme gallery is unavailable.');
    });
  if (options?.baseUrl) return load();
  catalog ??= load();
  return catalog;
}

export async function fetchManifest(theme) {
  if (!theme.manifestUrl) throw new Error('Unknown gallery theme source.');
  const url = new URL(theme.manifestUrl);
  const response = await fetch(url, { credentials: 'omit', signal: AbortSignal.timeout?.(8000) });
  if (!response.ok) throw new Error(`Could not load ${theme.name}.`);
  const manifest = await response.json();
  return { manifest: { ...manifest, palette: readPalette(manifest.palette) }, url };
}

export async function fetchThemeSource(theme) {
  const [{ manifest, url }, { readManifestAssets }] = await Promise.all([
    fetchManifest(theme), import('./asset-io.js'),
  ]);
  const assets = await readManifestAssets(manifest, async (file) => {
    const response = await fetch(new URL(file, url), { credentials: 'omit', signal: AbortSignal.timeout?.(8000) });
    if (!response.ok) throw new Error('Could not load ' + file + '.');
    return response.blob();
  });
  return { ...manifest, assets };
}
