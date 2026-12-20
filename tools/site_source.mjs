import { existsSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const local = new URL('../.local/firmware/', import.meta.url);
export const firmwareRoot = resolve(process.env.SITE_SOURCE_ROOT ??
  fileURLToPath(existsSync(local) ? local : new URL('../../gnarlyr/', import.meta.url)));
export const firmwareUrl = pathToFileURL(firmwareRoot + '/');
