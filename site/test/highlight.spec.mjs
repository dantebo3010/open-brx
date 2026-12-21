// The site build refuses highlight video files that do not come from one render (site/lib/highlight.mjs).
// Fixture folders only: nothing here reads or writes the real site/media.
import { test, expect } from '@playwright/test';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { highlight, HIGHLIGHT_FILES, sha256 } from '../lib/highlight.mjs';

const render = (edit = r => r) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'highlight-'));
  const files = {};
  for (const f of HIGHLIGHT_FILES) { fs.writeFileSync(path.join(dir, f), f); files[f] = sha256(Buffer.from(f)); }
  fs.writeFileSync(path.join(dir, 'highlight-16x9.json'), JSON.stringify(edit({ files, captions: ['The BRX, unlocked.'] })));
  return dir;
};
const dirs = [];
const check = edit => { const d = render(edit); dirs.push(d); return highlight(d); };
test.afterAll(() => { for (const d of dirs) fs.rmSync(d, { recursive: true, force: true }); });

test('one render: captions, no problems', () => {
  expect(check()).toEqual({ captions: ['The BRX, unlocked.'], problems: [] });
});

test('each file must match the render record', () => {
  for (const f of HIGHLIGHT_FILES) {
    const { problems, captions } = check(r => ({ ...r, files: { ...r.files, [f]: '0'.repeat(64) } }));
    expect(problems).toEqual([expect.stringContaining(`another render than ${f}`)]);
    expect(captions).toEqual([]);
  }
});

test('a missing file is named', () => {
  const d = render(); dirs.push(d);
  fs.rmSync(path.join(d, 'highlight-16x9-poster.jpg'));
  expect(highlight(d).problems).toEqual([expect.stringContaining('highlight-16x9-poster.jpg is missing')]);
});

test('captions must be a list of non-empty strings', () => {
  for (const captions of [undefined, [], [''], ['  '], [3]]) {
    expect(check(r => ({ ...r, captions })).problems).toEqual([expect.stringContaining('captions must be')]);
  }
});

test('a missing or broken record is a problem, not a crash', () => {
  const d = render(); dirs.push(d);
  for (const text of ['{', 'null', '3']) {
    fs.writeFileSync(path.join(d, 'highlight-16x9.json'), text);
    expect(highlight(d).problems).toEqual([expect.stringContaining('site/media/highlight-16x9.json:')]);
  }
});
