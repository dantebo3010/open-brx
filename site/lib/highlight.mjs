// The landing highlight video's files and their render record, site/media/highlight-16x9.json.
// site/video/build.mjs writes the record last; the site build reads it with highlight() below.
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

export const HIGHLIGHT_FILES = ['highlight-16x9.mp4', 'highlight-16x9.webm', 'highlight-16x9-poster.jpg'];
export const sha256 = buf => createHash('sha256').update(buf).digest('hex');

// The captions for screen readers, and every reason the files in `dir` are not one render.
export function highlight(dir) {
  const problems = [];
  const fix = 'copy all four files from site/video/out (site/video/README.md)';
  let record;
  try {
    record = JSON.parse(fs.readFileSync(path.join(dir, 'highlight-16x9.json'), 'utf8'));
    if (!record || typeof record !== 'object') throw new Error('not an object');
  } catch (e) {
    return { captions: [], problems: [`site/media/highlight-16x9.json: ${e.message}: ${fix}`] };
  }
  for (const f of HIGHLIGHT_FILES) {
    let buf;
    try { buf = fs.readFileSync(path.join(dir, f)); } catch { problems.push(`site/media/${f} is missing: ${fix}`); continue; }
    if (record.files?.[f] !== sha256(buf)) problems.push(`site/media/highlight-16x9.json is from another render than ${f}: ${fix}`);
  }
  const { captions } = record;
  if (!Array.isArray(captions) || !captions.length || !captions.every(c => typeof c === 'string' && c.trim())) {
    problems.push(`site/media/highlight-16x9.json: captions must be a list of non-empty strings: ${fix}`);
  }
  return { captions: problems.length ? [] : captions, problems };
}
