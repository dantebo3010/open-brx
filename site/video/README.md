# Open BRX highlight video

This folder contains the source for a silent landing page video.
The video lasts 63 seconds. It has 18 shots at 30 frames per second.
The landscape cut is 1280 by 720 pixels. The square cut is 720 by 720 pixels.
Both cuts use the same captures and captions. The square cut uses a different layout.

## Build

Use Node.js and the installed Playwright package in `site/node_modules`.
Use its installed Chromium browser. The build also needs ffmpeg and ffprobe.
The default paths are `/home/tony/.local/bin/ffmpeg` and `/home/tony/.local/bin/ffprobe`.
Set `FFMPEG` and `FFPROBE` to use other paths.
ffmpeg must have the `libx264` and `libvpx-vp9` encoders.

Run this command from the repository root:

```sh
node site/video/build.mjs
```

Or run this command from `site/`:

```sh
node video/build.mjs
```

Use `--only=landscape` or `--only=square` to build one cut.
Use `--keep-frames` to keep every composed JPEG frame and each UI capture.
For example:

```sh
node site/video/build.mjs --only=landscape --keep-frames
```

The inputs must already exist in `app/www/` and `webapp/mc/dist/`.
The script does not build or change either app.
It does not connect to taggers or to a live Mission Control server.

Set `VIDEO_MC_PORT`, `VIDEO_HUD_PORT` or `VIDEO_PORT` to select a local port.
An unset variable uses port 0. The operating system then selects a free port.
The servers bind to loopback only. The script reads each assigned port from the server.
It imports `serveStatic` and `closeServer` from `site/shots.mjs`.
That file has a main guard. Importing it does not capture site screenshots.
The video script does not use its fixed port constants.

## Output

The script writes these files to the ignored `site/video/out/` folder:

- `highlight-16x9.mp4` and `highlight-16x9.webm`
- `highlight-16x9-poster.jpg`
- `highlight-1x1.mp4` and `highlight-1x1.webm`
- `highlight-1x1-poster.jpg`
- `manifest-landscape-square.json`, or a manifest for the selected cut

MP4 uses H.264, `yuv420p` and `+faststart`.
WebM uses VP9 and `yuv420p`. Neither file has an audio track.
The target is less than 3 MB per video. The build fails at 5 MB.
The build also fails if a poster is 150 KB or larger.
These limits use decimal bytes.

Temporary files use a unique folder under `out/tmp/`.
The script removes that folder after a successful build unless you select `--keep-frames`.
It keeps the folder after a failure and prints its path.
Each retained cut folder has one JPEG per shot. With `--keep-frames`, it also has all 1890 frames.
The manifest records source hashes, tool versions, capture states, names and output sizes.
It records the retained frame folder when requested.
An exclusive lock stops concurrent builds from writing to this output folder.
After a forced process stop, check that no build is active before you remove `out/.build.lock`.

## Shots and claims

All line references below refer to `docs/platform/index.md` in this worktree.
`N` is the result of `modes(repo).length` from `site/lib/facts.mjs` at build time.
The current source returns 4. The caption does not store that number.
The raw UIs retain their own fixture values, such as ammo and health.
These values are not marketing counts.

| Time | Duration | Pixels | Caption | Backing line and claim |
| --- | --- | --- | --- | --- |
| 0 to 5 s | 5 s | `site/photos/hero.jpg` | The BRX, unlocked. | 1: The BRX, unlocked. |
| 5 to 9 s | 4 s | MC `?mock`, initial ARMORY screen | Check every tagger before play. | 28: faults show up before the match |
| 9 to 13 s | 4 s | MC PLAY tab | N game modes. Your rules. | 54: `modes` data block; 51: play defaults or change the rules |
| 13 to 17 s | 4 s | MC KIT tab | Set teams and loadouts. | 32: assign taggers, teams and loadout policy |
| 17 to 20 s | 3 s | MC LOBBY tab | Prepare the phones for play. | 24: Mission Control arms the phones |
| 20 to 23 s | 3 s | HUD `?demo&stage=loadout-primary` | Choose your loadout. | 44: primary, secondary and a perk; browse the arsenal |
| 23 to 26 s | 3 s | HUD `?demo&stage=live` | Health. Armour. Ammo. | 38: health and armour, ammo and reserve |
| 26 to 29 s | 3 s | HUD `?demo&stage=live-hit` | See each hit. | 38: the HUD calls the hits |
| 29 to 32 s | 3 s | HUD `?demo&stage=down` | See when you redeploy. | 45: how long until you redeploy |
| 32 to 35 s | 3 s | HUD `?demo&stage=redeploy` | Your phone runs your tagger. | 24: each phone runs its own tagger |
| 35 to 38 s | 3 s | `site/photos/weapon-assault_rifle.jpg` | Primary. Secondary. Perk. | 61: every player carries a primary, a secondary and a perk |
| 38 to 41 s | 3 s | `site/photos/weapon-shotgun.jpg` | Primary. Secondary. Perk. | 61: the same loadout claim |
| 41 to 43 s | 2 s | `site/photos/weapon-charge_rifle.jpg` | Primary. Secondary. Perk. | 61: the same loadout claim |
| 43 to 48 s | 5 s | `site/photos/grenade.jpg` | Shoot the hill objective. | 102: hill mode is an objective that players shoot |
| 48 to 51 s | 3 s | `site/photos/hero.jpg` | Nothing flashed. | 129: Nothing flashed. |
| 51 to 54 s | 3 s | Site colour and type | Open source. MIT licensed. | 126: Open source; 128: MIT licensed |
| 54 to 58 s | 4 s | Site colour and type | Protocol discovery: LaserTagMods; JEDGE / JBOX | 131: protocol discovery credit |
| 58 to 63 s | 5 s | Site colour and type | Open BRX; Get the app; /download/ | 3: Open BRX; 5: Get the app link and path |

The final card shows its three text parts together.
The credit card shows its two text parts together.
All authored captions have eight words or fewer.
The small `DEMO PLAYERS` label identifies fixture names. It is not a feature claim.
The LOBBY shot shows preparation. It does not show a live countdown.
The arsenal images show software weapon choices. They do not show extra physical taggers.

## Pixel sources

The script captures the real built UIs through Playwright.
Mission Control uses `?mock` and the same tabs as `site/shots.mjs`.
The HUD uses the stage harness in `app/src/demo.js`.
Its viewport is 891 by 411 CSS pixels. The MC viewport is 1280 by 800 CSS pixels.
The script fixes the browser clock and random seed.
It advances app timers to each stage, then checks the state before capture.
The hit state must have less health or armour than the live state.

The video holds the captured UI frames. It does not record continuous gameplay.
Photos use a slow 2.5 percent zoom. Captions stay still. Shots use clean cuts.
The composer uses explicit frame positions, not elapsed render time.
ffmpeg receives the frames through a pipe.
Static UI shots reuse the same frame bytes.
This keeps the capture cost low and the text stable.

`composer.html` loads `site/assets/site.css` with the `landing` class.
It uses the site's `--bg`, `--panel`, `--ink`, `--muted`, `--line-strong` and `--accent` variables.
It loads Oswald and Chakra Petch from `site/public/fonts/`.
The frame borders and cards use these colours. There are no external icons.
The browser blocks network requests outside the three local servers.

The only photo inputs are the five named JPEG files in the table.
No new imagery is generated. There is no field evidence.
`kit.jpg` is not used because a product label is visible on the tagger.
The script conceals address text and QR images in MC captures with an opaque panel colour.
It does not change the UI's claims or player data.
The HUD capture fails if its text contains an IP address.

## Fictional names

The MC mock roster contains REAPER, VIPER, NOMAD, GHOST, HAVOC, SABLE, ONYX and DRIFT.
The selected HUD stages use REAPER and can show VIPER or GHOST.
The hero photo shows REAPER.
These are demo callsigns, not real player names.
The video labels shots with player names as `DEMO PLAYERS`.
The successful build manifest lists names found in the visible UI text for each capture.
No capture has run in this sandbox, so the exact visible subset is not yet verified.

## Checks and round 1 status

The static checks passed for JavaScript syntax, scene duration, caption length and source anchors.
All requested HUD stage names and photo files exist.
The composer script parses. The authored files contain no em dashes.
The installed ffmpeg encoder list contains H.264 and VP9 encoders.

The full render command was attempted with `--keep-frames`.
The sandbox stopped the Node process at this error:

```text
Error: spawnSync /home/tony/.local/bin/ffmpeg EPERM
```

The request to run outside the sandbox was rejected:

```text
Rejected("approval request failed")
```

There are no rendered outputs. Output sizes are unknown.
Local server binding, Chromium capture and live stage checks could not run.
Neither cut has had a visual review at desktop or phone width.
The exact names, address masks, font rendering and caption placement remain unverified.
Encoding, duration probes, codec checks, audio checks, faststart checks and full decode checks could not run.
Poster sizes and video sizes remain unverified.
The build contains these output checks and fails before it publishes invalid files.
It publishes the requested cuts only after all of them pass.
Bit-for-bit repeatability across runs or tool versions has not been checked.
No repository-wide test suite was run. This change does not alter either app.
