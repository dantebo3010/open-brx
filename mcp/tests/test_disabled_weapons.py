"""F712 (Tony, 2026-12-20): "properly disable any weapons that we have not tested yet".

A weapon counts as tested only when a bench or field run fired it on a real gun through our stack (MC compile or
the phone). An emulator or sim result alone does not count. `ENABLED` is the evidence for each weapon a player can
get. A weapon without a line here must be `hidden` in weapons.json, and no path may compile it into a game. To
enable a weapon after its bench step passes, remove `hidden` from its row and add its evidence here."""
from __future__ import annotations

import copy

from brx_mcp.mc import powerups
from brx_mcp.mc.compile import Compiler, WeaponCatalog
from _session import mk_loadout_session

# id -> the strongest real-gun evidence (the full table: docs/experiment-log/2026-12.md, F712).
ENABLED = {
    "assault_rifle": "field 2026-12-06: 237 hits in 6 matches",
    "burst_rifle": "field 2026-10-17: 188 hits",
    "shotgun": "field 2026-12-06: 33 hits in 4 matches",
    "sniper_rifle": "field 2026-12-06: 58 hits in 8 matches",
    "amr": "field 2026-12-06: 35 hits in 3 matches",
    "suppressor": "field 2026-12-06: 85 hits in 3 matches",
    "energy_rifle": "field 2026-12-06: 203 hits in 6 matches",
    "charge_rifle": "field 2026-12-06: 60 hits in 6 matches",
    "usp": "field 2026-10-17: 257 hits",
    "deagle": "field 2026-10-17: 41 hits",
    "toxin_rifle": "field 2026-10-17: 48 hits",
    "rocket_launcher": "bench 2026-10-02, F381: Tony fired four pickup rockets from the phone",
    "rail_gun": "bench 2026-11-15 session: 3 hits from the pickup",
}


def _rows() -> list[dict]:
    return WeaponCatalog()._rows


def _hidden_ids() -> list[str]:
    # melee is hidden, but every player carries it and no loadout or pickup names it
    return sorted(w["weapon_id"] for w in _rows() if w.get("hidden") and w["weapon_id"] != "melee")


def test_every_visible_weapon_has_real_gun_evidence():
    visible = {w["weapon_id"] for w in _rows() if not w.get("hidden")}
    assert visible == set(ENABLED), (f"visible without evidence: {sorted(visible - set(ENABLED))}; "
                                     f"evidence for a hidden or unknown row: {sorted(set(ENABLED) - visible)}")


def test_an_untested_weapon_keeps_its_definition():
    """Disabling is one flag: the row stays, so the bench can arm it and a later change can enable it."""
    assert "stripper" in _hidden_ids()
    assert WeaponCatalog().resolve("stripper", 0).startswith("$WEAP,0,")


def _compile_all(s) -> dict[str, list[str]]:
    """Every player's compiled bundle, as `push_config` builds it, and the weapon ids of each player's kit."""
    out = {}
    for p in s.players.values():
        s.compiler.compile(s._compile_config(), p, s.teams)
        out[p["player_id"]] = [w["weapon_id"] for w in (p.get("loadout") or {}).get("weapons") or []]
    return out


def test_the_compiler_refuses_a_hidden_weapon():
    s, *_ = mk_loadout_session(2, compiler=Compiler())
    p = next(iter(s.players.values()))
    for wid in _hidden_ids():
        p["loadout"] = {"weapons": [{"weapon_id": "assault_rifle"}, {"weapon_id": wid}]}
        try:
            s.compiler.compile(s._compile_config(), p, s.teams)
        except ValueError as e:
            assert "F712" in str(e), e
        else:
            raise AssertionError(f"{wid} compiled into a game")


def test_validate_warns_on_a_hidden_weapon():
    """F712 follow-up: validate() names a hidden weapon as a warning (not an error, so a resumed match still
    validates). CONTROL: the same roster with an enabled weapon gives no such warning."""
    s, *_ = mk_loadout_session(2, compiler=Compiler())
    p = next(iter(s.players.values()))
    p["loadout"] = {"weapons": [{"weapon_id": "assault_rifle"}, {"weapon_id": "stripper"}]}
    out = s.compiler.validate(s._compile_config(), list(s.players.values()))
    assert any("BREACHER IS DISABLED" in w for w in out["warnings"]), out["warnings"]
    assert not any("stripper" in e.lower() or "BREACHER" in e for e in out["errors"]), out["errors"]
    p["loadout"] = {"weapons": [{"weapon_id": "assault_rifle"}, {"weapon_id": "shotgun"}]}
    out = s.compiler.validate(s._compile_config(), list(s.players.values()))
    assert not any("IS DISABLED" in w for w in out["warnings"]), out["warnings"]


def test_a_saved_kit_naming_a_hidden_weapon_remaps_silently():
    """A kit saved before the weapon was hidden: a secondary drops, a primary becomes the pool's first. No warning."""
    s, *_ = mk_loadout_session(2, compiler=Compiler())
    hidden = set(_hidden_ids())
    for wid in sorted(hidden):
        for lo in ({"weapons": [{"weapon_id": "assault_rifle"}, {"weapon_id": wid}]}, {"weapons": [{"weapon_id": wid}]}):
            kit = s._check_loadout(copy.deepcopy(lo))
            assert not {w["weapon_id"] for w in kit["weapons"]} & hidden, (wid, kit)


def test_a_saved_policy_naming_a_hidden_weapon_never_reaches_a_gun():
    s, *_ = mk_loadout_session(2, compiler=Compiler())
    hidden = set(_hidden_ids())
    for wid in sorted(hidden):
        for slot in ("primary", "secondary"):
            base = s.config["loadout_policy"][slot]
            s.config["loadout_policy"][slot] = {**base, "choice": "fixed", "fixed_id": wid, "only_ids": []}
            pool = s.loadout_pool()
            assert not set(pool["primary"]) & hidden and not set(pool["secondary_weapons"]) & hidden, (wid, slot, pool)
            if (wid, slot) in (("stripper", "secondary"), ("smoke_gun", "secondary")):   # Tony 2026-12-21: slot off
                assert s.policy()[slot]["choice"] == "off" and not pool["secondary_weapons"], (s.policy()[slot], pool)
                assert s._pool_refusal(slot) is None, s._pool_refusal(slot)
            s.config["loadout_policy"][slot] = {**base, "choice": "player", "only_ids": [wid]}
            pool = s.loadout_pool()
            assert not set(pool["primary"]) & hidden and not set(pool["secondary_weapons"]) & hidden, (wid, slot, pool)
            if (wid, slot) in (("stripper", "secondary"), ("smoke_gun", "secondary")):   # Tony 2026-12-21: slot off
                assert s.policy()[slot]["choice"] == "off" and not pool["secondary_weapons"], (s.policy()[slot], pool)
                assert s._pool_refusal(slot) is None, s._pool_refusal(slot)
            s.config["loadout_policy"][slot] = base
    for kits in _compile_all(s).values():
        assert not set(kits) & hidden, kits


def test_a_phone_cannot_pick_or_try_a_hidden_weapon():
    s, net, clock, ps = mk_loadout_session(2, compiler=Compiler())
    p = next(iter(s.players.values()))
    nid = p.get("node_id") or "node0"
    before = copy.deepcopy(p.get("loadout"))
    for wid in _hidden_ids():
        for slot in ("primary", "secondary"):
            s._on_loadout_request(nid, p["player_id"], {"slot": slot, "kind": "weapon", "id": wid, "try": True})
            assert p.get("loadout") == before, (wid, slot, p.get("loadout"))
            assert s.trying.get(p["player_id"]) != wid
    assert not set(_compile_all(s)[p["player_id"]]) & set(_hidden_ids())
    # CONTROL: the same request with an enabled weapon changes the kit, so the refusals above are the hidden check
    s._on_loadout_request(nid, p["player_id"], {"slot": "secondary", "kind": "weapon", "id": "shotgun"})
    assert p.get("loadout") != before, p.get("loadout")


def test_a_pickup_preset_whose_weapon_is_hidden_is_not_offered():
    rows = copy.deepcopy(_rows())
    for r in rows:
        if r["weapon_id"] == "rail_gun":
            r["hidden"] = True
    cat = WeaponCatalog(rows)
    offered = [r["preset"] for r in powerups.presets_view(True, cat)["presets"]]
    assert "rail_gun" not in offered and "rockets" in offered, offered
    try:
        powerups.expand("rail_gun", cat)
    except ValueError as e:
        assert "DISABLED" in str(e)
    else:
        raise AssertionError("a hidden pickup weapon was expanded into a station item")
    assert "rail_gun" in [r["preset"] for r in powerups.presets_view(True)["presets"]], "the shipped rail gun is enabled"


def test_a_hidden_pickup_weapon_cannot_compile():
    s, *_ = mk_loadout_session(2, compiler=Compiler())
    p = next(iter(s.players.values()))
    cfg = {**s._compile_config(), "powerups": [{"weapon_id": "stripper", "slot": 2}]}
    try:
        s.compiler.compile(cfg, p, s.teams)
    except ValueError as e:
        assert "F712" in str(e), e
    else:
        raise AssertionError("a hidden weapon compiled as a pickup")


def test_a_restored_player_kit_naming_a_hidden_weapon_remaps_silently():
    """`snapshot_codec.restore_snapshot` and a parked player's return re-fit each stored kit with `policy.apply`."""
    from brx_mcp.mc import policy as _policy
    s, *_ = mk_loadout_session(2, compiler=Compiler())
    hidden = set(_hidden_ids())
    for wid in sorted(hidden):
        for lo in ({"weapons": [{"weapon_id": "assault_rifle"}, {"weapon_id": wid}]}, {"weapons": [{"weapon_id": wid}]}):
            kit = _policy.apply(s.policy(), s.loadout_pool(), copy.deepcopy(lo), *s._catalog_rows())
            assert kit["weapons"] and not {w["weapon_id"] for w in kit["weapons"]} & hidden, (wid, kit)


def test_a_station_item_whose_weapon_is_hidden_later_drops_and_the_push_goes_through():
    """A stored or restored station item never passes `expand` again. When its weapon is hidden later, the item
    drops (as an F331 invalid item does), and the compile rail never refuses the whole push for it."""
    from _powerups import powerup_live, powerup_session, powerup_station
    s, clock = powerup_session()
    powerup_station(s, "u1", 5, "rail_gun")
    powerup_station(s, "u2", 6, "rockets")                         # CONTROL: an enabled pickup keeps its item
    by_id = s.compiler.catalog._by_id
    by_id["rail_gun"] = {**by_id["rail_gun"], "hidden": True}      # a copy: the shared row stays enabled
    powerup_live(s, clock)
    assert "item" not in s.stations["u1"]["assigned"]
    assert s.stations["u2"]["assigned"]["item"]["weapon_id"] == "rocket_launcher"
    assert s.bundles and not any(p["weapon_id"] == "rail_gun" for p in s._compile_config().get("powerups") or [])


def test_a_hidden_support_secondary_turns_the_slot_off_never_a_lethal_weapon():
    """Tony 2026-12-21: a saved game whose secondary named only the Breacher keeps that slot off. Break it once (let
    `_siblings` fall through to CLOSE) and watch the Shotgun come back."""
    from brx_mcp.mc.pieces import drop_retired_policy
    for rule in ({"choice": "fixed", "fixed_id": "stripper", "only_ids": []},
                 {"choice": "player", "fixed_id": None, "only_ids": ["stripper"]},
                 {"choice": "player", "fixed_id": None, "only_ids": ["stripper", "smoke_gun"]},
                 {"choice": "player", "fixed_id": "shotgun", "only_ids": ["stripper"]}):   # a stale fixed_id
        out = drop_retired_policy({"secondary": {"kinds": ["weapon"], "exclude_tags": [], **rule}})["secondary"]
        assert out["choice"] == "off" and out["fixed_id"] is None and out["only_ids"] == [], (rule, out)
    mixed = {"choice": "player", "fixed_id": None, "only_ids": ["stripper", "shotgun"], "kinds": ["weapon"], "exclude_tags": []}
    out = drop_retired_policy({"secondary": mixed})["secondary"]
    assert out["choice"] == "player" and out["only_ids"] == ["shotgun"], out
