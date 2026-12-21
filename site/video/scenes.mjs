import { modes } from '../lib/facts.mjs';

// Each caption cites a line and a literal anchor in the landing page.
export function scenes(repo) {
  return [
    { id: 'hero', seconds: 5, photo: 'hero', caption: 'The BRX, unlocked.', line: 1, anchor: 'The BRX, unlocked.' },
    { id: 'mc-armory', seconds: 4, ui: 'mc', layout: 'cards', regions: [{ selector: '[data-gun-card]', nth: 0 }, { selector: '[data-gun-card]', nth: 1 }], caption: 'Check every tagger before play.', line: 28, anchor: '**Readiness board.**' },
    { id: 'mc-play', seconds: 4, ui: 'mc', layout: 'modes', regions: modes(repo).map((_, nth) => ({ selector: '[aria-label="game mode"] button', nth })), caption: `${modes(repo).length} game modes. Your rules.`, line: 54, anchor: 'modes' },
    { id: 'mc-kit', seconds: 4, ui: 'mc', layout: 'kit', regions: [
      { selector: '.kit-row', take: 3 }, { selector: '[aria-label="team"]', padding: 8 }, { selector: '.kit-rail > :nth-child(-n+3)', take: 3 },
    ], caption: 'Set teams and loadouts.', line: 32, anchor: 'assign taggers, teams and loadout policy' },
    { id: 'mc-lobby', seconds: 3, ui: 'mc', layout: 'lobby', regions: [{ selector: '[data-lobby-primary]', padding: 10 }], caption: 'Prepare the phones for play.', line: 24, anchor: 'arms the phones' },
    { id: 'hud-loadout', seconds: 3, ui: 'hud', stage: 'loadout-primary', caption: 'Choose your loadout.', line: 44, anchor: '**Loadout.**' },
    { id: 'hud-live', seconds: 3, ui: 'hud', stage: 'live', caption: 'Health. Armour. Ammo.', line: 38, anchor: 'health and armour, ammo and reserve' },
    { id: 'hud-hit', seconds: 3, ui: 'hud', stage: 'live-hit', caption: 'See each hit.', line: 38, anchor: 'calls the hits' },
    { id: 'hud-down', seconds: 3, ui: 'hud', stage: 'down', caption: 'See when you redeploy.', line: 45, anchor: 'how long until you redeploy' },
    { id: 'hud-armed', seconds: 3, ui: 'hud', stage: 'armed', caption: 'Your phone runs your tagger.', line: 24, anchor: 'Each phone runs its own tagger' },
    { id: 'arsenal-a', seconds: 3, photo: 'weapon-assault_rifle', caption: 'Every weapon is its own data.', line: 61, anchor: 'Each weapon is written to the tagger as its own data' },
    { id: 'arsenal-b', seconds: 3, photo: 'weapon-shotgun', caption: 'Different weapons. Same tagger.', line: 61, anchor: 'feel like different weapons on the same tagger' },
    { id: 'arsenal-c', seconds: 2, photo: 'weapon-charge_rifle', caption: 'Different weapons. Same tagger.', line: 61, anchor: 'feel like different weapons on the same tagger' },
    { id: 'objective', seconds: 3, photo: 'grenade', caption: 'Shoot the hill objective.', line: 102, anchor: 'shot rather than stood on' },
    { id: 'stock', seconds: 3, photo: 'hero', caption: 'Nothing flashed.', line: 129, anchor: '**Nothing flashed.**' },
    { id: 'open', seconds: 3, caption: 'Open source. MIT licensed.', line: 128, anchor: '**MIT licensed.**' },
    { id: 'credit', seconds: 3, caption: 'Protocol discovery: LaserTagMods', detail: 'JEDGE / JBOX', line: 131, anchor: 'Protocol discovery: LaserTagMods (JEDGE / JBOX)' },
    { id: 'end', seconds: 3, photo: 'hero', ending: true, caption: 'Open BRX', detail: 'Get the app', line: 5, anchor: '[Get the app](/download/)' },
  ];
}
