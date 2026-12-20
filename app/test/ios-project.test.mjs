// The store settings ios-setup.sh writes into the generated Xcode project (scripts/ios-project.py): the version,
// the build number and the privacy manifest. Run against Capacitor's own iOS template, the project `cap add ios`
// starts from, so a template change that moves an anchor fails here and not at an App Store upload.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';

const APP = new URL('..', import.meta.url).pathname;
const TEMPLATE = path.join(APP, 'node_modules/@capacitor/cli/assets/ios-spm-template.tar.gz');
const py = (...a) => spawnSync('python3', a, { cwd: APP, encoding: 'utf8' });

test('ios-project.py stamps the version and adds the privacy manifest to the App target, once', ctx => {
  if (!fs.existsSync(TEMPLATE)) return ctx.skip('no Capacitor CLI template (run npm ci in app/)');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'ios-project-'));
  ctx.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  assert.equal(spawnSync('tar', ['-xzf', TEMPLATE, '-C', dir]).status, 0);
  const pbx = path.join(dir, 'App/App.xcodeproj/project.pbxproj');
  const ver = py('scripts/app_version.py', 'version').stdout.trim();
  const build = py('scripts/app_version.py', 'build').stdout.trim();

  let r = py('scripts/ios-project.py', dir);
  assert.equal(r.status, 0, r.stderr);
  const once = fs.readFileSync(pbx, 'utf8');
  r = py('scripts/ios-project.py', dir);
  assert.equal(r.status, 0, r.stderr);
  assert.equal(fs.readFileSync(pbx, 'utf8'), once, 'a re-run changes nothing');

  assert.equal(once.match(/MARKETING_VERSION = ([^;]+);/g)?.every(l => l.includes(ver)), true);
  assert.equal(once.match(/CURRENT_PROJECT_VERSION = ([^;]+);/g)?.every(l => l.endsWith(` ${build};`)), true);
  // six mentions: the build file and the file reference (twice each), the App group, the Resources phase
  assert.equal(once.match(/PrivacyInfo\.xcprivacy/g)?.length, 6);
  assert.match(once, /files = \(\n\t+B0B0C0DE0000000000000002 \/\* PrivacyInfo\.xcprivacy in Resources \*\/,/);
  assert.deepEqual(fs.readFileSync(path.join(dir, 'App/App/PrivacyInfo.xcprivacy')),
    fs.readFileSync(path.join(APP, 'scripts/ios/PrivacyInfo.xcprivacy')));
});

test('one build-number formula for Android and iOS, and it refuses a number it cannot hold', () => {
  const r = py('-c', 'import sys; sys.path.insert(0, "scripts"); from app_version import build_number as b; print(b("0.4.14"), b("1.2.3"))');
  assert.equal(r.stdout.trim(), '414 10203');
  assert.notEqual(py('-c', 'import sys; sys.path.insert(0, "scripts"); from app_version import build_number as b; b("0.100.0")').status, 0);
  assert.notEqual(py('-c', 'import sys; sys.path.insert(0, "scripts"); from app_version import build_number as b; b("0.4.51-rc1")').status, 0, 'a pre-release would reuse 0.4.51\'s build number');
  const android = fs.readFileSync(path.join(APP, 'scripts/android-setup.sh'), 'utf8');
  assert.match(android, /from app_version import build_number, version/);
  const ios = fs.readFileSync(path.join(APP, 'scripts/ios-setup.sh'), 'utf8');
  assert.match(ios, /python3 scripts\/ios-project\.py ios/);
});

test('the privacy manifest declares no tracking and no collected data', () => {
  const x = fs.readFileSync(path.join(APP, 'scripts/ios/PrivacyInfo.xcprivacy'), 'utf8');
  assert.match(x, /<key>NSPrivacyTracking<\/key>\s*<false\/>/);
  assert.match(x, /<key>NSPrivacyCollectedDataTypes<\/key>\s*<array\/>/);
  assert.match(x, /NSPrivacyAccessedAPICategoryUserDefaults[\s\S]*CA92\.1/);
});
