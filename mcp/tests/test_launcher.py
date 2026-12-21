"""The newcomer launcher (`./start.sh` / `start.cmd` -> `scripts/start.mjs`): its options and its
`--report` path, run as a real `node` process the way a user runs it.

The full setup path (pip, npm ci, a console build) needs the network and a minute, so it is not run
here: a fresh-clone run is the check for that. `--report` is run for real when the repo's `.venv` is
already set up (the start script then skips the install), and skips cleanly when it is not.

Every identifier in the fixture session is MADE UP (it comes from _report.make_evidence).
"""
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path

from _skip import Skipped, needs
from _report import assert_clean, make_evidence, members

REPO = Path(__file__).resolve().parents[2]
START = REPO / "scripts" / "start.mjs"
NODE = shutil.which("node")
VENV_PY = REPO / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run_start(*args: str, env: dict | None = None, timeout: float = 120) -> subprocess.CompletedProcess:
    return subprocess.run([NODE or "node", str(START), *args], cwd=REPO, env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=timeout)


def test_help_lists_every_option_the_parser_accepts():
    needs(NODE, "node")
    res = run_start("--help")
    assert res.returncode == 0, res.stderr
    src = START.read_text(encoding="utf-8")
    known = re.search(r"const known = new Set\(\[([^\]]*)\]\)", src)
    assert known, "start.mjs no longer declares its options in `known`"
    for flag in re.findall(r"'(--[a-z-]+)'", known.group(1)):
        assert flag in res.stdout, f"{flag} is accepted but --help does not mention it"


def test_an_unknown_option_stops_with_the_usage():
    needs(NODE, "node")
    res = run_start("--no-such-option")
    assert res.returncode == 2
    assert "Unknown option: --no-such-option" in res.stderr
    assert "--report" in res.stderr


def _install_stamp(repo: Path) -> str:
    """The python() install stamp: pyproject.toml then constraints.txt (a missing file hashes as empty)."""
    h = hashlib.sha256()
    for name in ("pyproject.toml", "constraints.txt"):
        f = repo / "mcp" / name
        h.update(f.read_bytes() if f.exists() else b"")
    return h.hexdigest()[:16]


def _node_eval(code: str, *args: str) -> str:
    res = subprocess.run([NODE or "node", "--input-type=module", "-e", code, *args], cwd=REPO, capture_output=True,
                         text=True, timeout=60)
    assert res.returncode == 0, res.stderr
    return res.stdout.strip()


def _types(major: int, minor: int) -> str:
    return f"APP_MAJOR = {major}\nAPP_MINOR = {minor}\n"


def _warning(old: str, new: str) -> str:
    code = ("import {phonesWarning} from './scripts/lib/launcher.mjs';"
            "console.log(phonesWarning(process.argv[1], process.argv[2]) ?? 'NONE')")
    return _node_eval(code, old, new)


def test_the_warning_prints_when_the_app_minor_changes_and_not_otherwise():
    needs(NODE, "node")
    assert "PHONES MUST UPDATE TOO" in _warning(_types(0, 4), _types(0, 5))
    assert "0.4 to 0.5" in _warning(_types(0, 4), _types(0, 5))
    assert "PHONES MUST UPDATE TOO" in _warning(_types(0, 9), _types(1, 0))
    assert _warning(_types(0, 4), _types(0, 4)) == "NONE"
    assert _warning(_types(1, 2), _types(1, 3)) == "NONE"  # from 1.0 on only MAJOR is breaking
    assert _warning("garbage", _types(0, 5)) == "NONE"      # an unreadable file never blocks an update


def test_the_install_stamp_changes_when_constraints_change():
    needs(NODE, "node")
    root = Path(tempfile.mkdtemp(prefix="brx-stamp-test-"))
    try:
        (root / "mcp").mkdir()
        (root / "mcp" / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        code = "import {installStamp} from './scripts/lib/launcher.mjs'; console.log(installStamp(process.argv[1]))"
        none = _node_eval(code, str(root))
        assert none == _install_stamp(root)
        (root / "mcp" / "constraints.txt").write_text("bleak==1\n", encoding="utf-8")
        one = _node_eval(code, str(root))
        (root / "mcp" / "constraints.txt").write_text("bleak==2\n", encoding="utf-8")
        two = _node_eval(code, str(root))
        assert len({none, one, two}) == 3
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def test_constraints_pin_every_runtime_dependency():
    from importlib import metadata

    pins = {}
    for line in (REPO / "mcp" / "constraints.txt").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            assert re.fullmatch(r"[A-Za-z0-9_.-]+==[0-9][A-Za-z0-9.]*", line.strip()), line
            pins[_norm(line.split("==")[0])] = line.strip()
    assert pins["bleak"] == "bleak==3.0.2", "bleak stays on the tested 3.0.2 (Windows 11 only; see the comment in constraints.txt)"
    try:
        from packaging.requirements import Requirement
    except ImportError:
        raise Skipped("packaging")
    roots = ("bleak", "mcp", "websockets", "starlette", "uvicorn", "zeroconf")
    for r in roots:
        try:
            metadata.distribution(r)
        except metadata.PackageNotFoundError:
            raise Skipped(f"{r} is not installed here")
    backends = re.compile(r"^(pyobjc-.*|winrt-.*|dbus-fast)$")  # platform BLE backends, bounded by bleak itself
    seen, missing = set(), set()
    todo = [(r, frozenset()) for r in roots]
    while todo:
        raw, extras = todo.pop()
        name = _norm(raw)
        if (name, extras) in seen:
            continue
        seen.add((name, extras))
        if not backends.match(name) and name not in pins:
            missing.add(name)
        try:
            reqs = metadata.requires(name) or []
        except metadata.PackageNotFoundError:
            continue  # an optional or other-platform package that is not installed here
        for text in reqs:
            req = Requirement(text)
            # A requirement behind `extra == "x"` counts only when something asked for that extra
            # (mcp needs `pyjwt[crypto]`, which is where cryptography and cffi come from).
            if req.marker is None or any(req.marker.evaluate({"extra": e}) for e in (extras or {""})):
                todo.append((req.name, frozenset(_norm(e) for e in req.extras)))
    assert not missing, f"runtime dependencies with no pin in constraints.txt: {sorted(missing)}"


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"})


def _update_prompt_run(minor_after: int) -> str:
    """Run start.mjs in a throwaway clone that is one commit behind, with no python, brew or winget on PATH
    so the run stops right after the update step. Returns stdout. No terminal is attached."""
    base = Path(tempfile.mkdtemp(prefix="brx-update-test-"))
    try:
        origin, clone = base / "origin", base / "clone"
        origin.mkdir()
        _git(origin, "init", "-q", "-b", "main")
        for rel in ("scripts/start.mjs", "scripts/lib/launcher.mjs", "scripts/lib/bundles.mjs", "scripts/lib/cloudflared.mjs"):
            (origin / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO / rel, origin / rel)
        types = origin / "mcp" / "brx_mcp" / "mc" / "types.py"
        types.parent.mkdir(parents=True)
        types.write_text(_types(0, 4), encoding="utf-8")
        _git(origin, "add", "-A")
        _git(origin, "commit", "-qm", "one")
        _git(base, "clone", "-q", str(origin), str(clone))
        types.write_text(_types(0, minor_after), encoding="utf-8")
        (origin / "new.txt").write_text("x", encoding="utf-8")
        _git(origin, "add", "-A")
        _git(origin, "commit", "-qm", "two")
        bin_dir = base / "bin"
        bin_dir.mkdir()
        for tool in ("node", "git"):
            (bin_dir / tool).symlink_to(shutil.which(tool))
        env = {"PATH": str(bin_dir), "HOME": str(base), "BRX_MCP_HOME": str(base / "home"), "NO_COLOR": "1"}
        res = subprocess.run([str(bin_dir / "node"), str(clone / "scripts" / "start.mjs")], cwd=clone, env=env,
                             stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
        assert (clone / "new.txt").exists() is False, "a run with no terminal must not update"
        return res.stdout
    finally:
        shutil.rmtree(base, ignore_errors=True)


def test_the_update_prompt_defaults_to_no_without_a_terminal():
    needs(NODE and shutil.which("git"), "node and git")
    out = _update_prompt_run(4)
    assert "Update now? [y/N] no (default)" in out, out
    assert "kept the current version" in out
    assert "PHONES MUST UPDATE TOO" not in out


def test_the_update_prompt_warns_before_the_question_when_the_app_version_changes():
    needs(NODE and shutil.which("git"), "node and git")
    out = _update_prompt_run(5)
    assert "PHONES MUST UPDATE TOO" in out, out
    assert out.index("PHONES MUST UPDATE TOO") < out.index("Update now?")
    assert "Update now? [y/N] no (default)" in out


def _offline_run(imports_ok: bool, has_pip: bool = True) -> subprocess.CompletedProcess:
    """Run start.mjs --no-update in a throwaway folder whose fake venv python reports 3.12, imports fine or
    not, and fails every pip call (offline). Only node is on PATH, so the run ends at the console step
    ("npm is missing") and never installs anything."""
    base = Path(tempfile.mkdtemp(prefix="brx-offline-test-"))
    try:
        for rel in ("scripts/start.mjs", "scripts/lib/launcher.mjs", "scripts/lib/bundles.mjs", "scripts/lib/cloudflared.mjs"):
            (base / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO / rel, base / rel)
        (base / "mcp").mkdir()
        (base / "mcp" / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        (base / "mcp" / "constraints.txt").write_text("bleak<3\n", encoding="utf-8")
        py = base / ".venv" / "bin" / "python"
        py.parent.mkdir(parents=True)
        py.write_text("#!/bin/sh\ncase \"$*\" in\n  *'import sys'*) echo '3 12';;\n"
                      f"  *'-m pip --version'*) exit {0 if has_pip else 1};;\n  *'-m pip'*) exit 1;;\n"
                      f"  *) exit {0 if imports_ok else 1};;\nesac\n", encoding="utf-8")
        py.chmod(0o755)
        bin_dir = base / "bin"
        bin_dir.mkdir()
        (bin_dir / "node").symlink_to(shutil.which("node"))
        env = {"PATH": str(bin_dir), "HOME": str(base), "BRX_MCP_HOME": str(base / "home"), "NO_COLOR": "1"}
        return subprocess.run([str(bin_dir / "node"), str(base / "scripts" / "start.mjs"), "--no-update"], cwd=base,
                              env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
    finally:
        shutil.rmtree(base, ignore_errors=True)


def test_an_offline_reinstall_failure_still_starts_with_the_installed_packages():
    needs(NODE and os.name != "nt", "node on a POSIX shell")
    res = _offline_run(imports_ok=True)
    out = res.stdout + res.stderr
    assert "could not update Python packages, starting with the installed ones" in out, out
    assert "run start.sh online before the next match" in out
    assert "Setup stopped: pip" not in out
    assert "[3/5]" in out, "the launch must go on to the next step"
    res = _offline_run(imports_ok=True, has_pip=False)   # a venv with no pip (uv venv) that imports still starts
    assert "could not update Python packages" in res.stdout + res.stderr and "has no pip" not in res.stdout + res.stderr


def test_an_offline_failure_with_a_broken_venv_stays_fatal():
    needs(NODE and os.name != "nt", "node on a POSIX shell")
    res = _offline_run(imports_ok=False)
    out = res.stdout + res.stderr
    assert "Setup stopped: pip could not install" in out, out
    assert "[3/5]" not in out


def test_a_venv_without_pip_is_not_reused():
    """An interrupted --get-pip run leaves a .venv with no pip; reusing it would fail every later start."""
    needs(NODE and os.name != "nt", "node on a POSIX shell")
    res = _offline_run(imports_ok=False, has_pip=False)
    out = res.stdout + res.stderr
    assert ".venv has no pip. Delete it and make a new one?" in out, out
    assert "Setup stopped: .venv has no pip." in out, out


def _venv_ready() -> bool:
    """True when start.mjs's python() step will skip the install (same stamp rule as start.mjs)."""
    stamp = REPO / ".venv" / ".open-brx-stamp"
    if not VENV_PY.exists() or not stamp.exists():
        return False
    return stamp.read_text(encoding="utf-8").strip() == _install_stamp(REPO)


def test_report_makes_a_clean_zip_and_opens_the_issue_form():
    needs(NODE, "node")
    needs(_venv_ready(), "a set-up .venv (run ./start.sh --setup-only once)")
    root = Path(tempfile.mkdtemp(prefix="brx-launcher-test-"))
    try:
        ev, _armory, _ = make_evidence(root)
        # Stand-ins for the browser and the file manager: they record what they were given, so the
        # test proves the launcher asked for both without opening anything on the developer's desktop.
        fake = root / "bin"
        fake.mkdir()
        opened = root / "opened.txt"
        for name in ("xdg-open", "open", "browser"):
            script = fake / name
            script.write_text(f"#!/bin/sh\necho \"{name} $*\" >> '{opened}'\n", encoding="utf-8")
            script.chmod(script.stat().st_mode | stat.S_IXUSR)
        env = {**os.environ, "BRX_MCP_HOME": str(root), "PATH": f"{fake}{os.pathsep}{os.environ['PATH']}",
               "BROWSER": str(fake / "browser"), "NO_COLOR": "1"}
        res = run_start("--report", "launch-abc", env=env)
        out = res.stdout + res.stderr
        assert res.returncode == 0, out
        assert "[2/2] Making a bug report" in out, out
        zips = list(ev.glob("open-brx-report-*.zip"))
        assert len(zips) == 1, out
        files = members(zips[0])
        assert {"README.txt", "session.sqlite", "mc.log", "diag.json", "environment.json"} <= set(files)
        assert_clean(files)
        assert zipfile.is_zipfile(zips[0])
        seen = opened.read_text(encoding="utf-8") if opened.exists() else ""
        assert "github.com/tony99nyr/open-brx/issues/new?template=bug_report.yml" in seen, seen
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_report_without_any_session_says_what_to_do():
    needs(NODE, "node")
    needs(_venv_ready(), "a set-up .venv (run ./start.sh --setup-only once)")
    root = Path(tempfile.mkdtemp(prefix="brx-launcher-test-"))
    try:
        env = {**os.environ, "BRX_MCP_HOME": str(root), "BROWSER": "true", "NO_COLOR": "1"}
        res = run_start("--report", env=env)
        assert res.returncode != 0
        assert "start.sh" in res.stdout + res.stderr
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_package_node_engine_matches_launcher_floor():
    from _node import run_node

    package = json.loads((REPO / "package.json").read_text())
    floor = run_node("import('./scripts/lib/launcher.mjs').then(m => console.log(m.NODE_FLOOR))", cwd=REPO)
    assert package["engines"]["node"] == f">={floor}"
    # Every place a newcomer meets the floor says the same number (OP5 review: start.sh was left at 20.11).
    major, minor = floor.split(".")
    sh = (REPO / "start.sh").read_text()
    assert f"Node.js {floor} or later" in sh and f"a>{major}||(a==={major}&&b>={minor})" in sh, "start.sh"
    assert floor in (REPO / "scripts" / "start.ps1").read_text(), "start.ps1"
    assert f"Node.js {floor} or later" in (REPO / "docs" / "platform" / "install.md").read_text(), "install.md"
    for f in ("start.sh", "scripts/start.ps1", "scripts/start.mjs", "docs/platform/install.md", "package.json"):
        assert "20.11" not in (REPO / f).read_text(), f


def test_npm_install_state_tracks_declared_and_installed_markers():
    from _node import run_node_json

    with tempfile.TemporaryDirectory() as tmp:
        package = Path(tmp)
        (package / "package.json").write_text('{"name":"sample"}')
        (package / "package-lock.json").write_text('{"lockfileVersion":3}')
        expr = ("import('./scripts/lib/launcher.mjs').then(m => "
                f"console.log(JSON.stringify(m.npmInstallState({json.dumps(str(package))}))))")
        state = run_node_json(expr, cwd=REPO)
        assert len(state["declared"]) == 16 and state["installed"] is None, state
        modules = package / "node_modules"
        modules.mkdir()
        (modules / ".package-lock.json").write_text('{"lockfileVersion":3}')
        installed = run_node_json(expr, cwd=REPO)["installed"]
        assert installed and len(installed) == 64


def _cloudflared_run(version: str, extra_args: tuple[str, ...] = (), installed: bool = True) -> subprocess.CompletedProcess:
    """Run start.mjs --setup-only through the cloudflared step. A fake python, npm and cloudflared are
    on PATH, and a fresh cloudflared.json (latest == the installed version) means no network call and no upgrade.
    --setup-only ends the run before Mission Control starts."""
    base = Path(tempfile.mkdtemp(prefix="brx-cfd-test-"))
    try:
        for rel in ("scripts/start.mjs", "scripts/lib/launcher.mjs", "scripts/lib/bundles.mjs", "scripts/lib/cloudflared.mjs",
                    "mcp/brx_mcp/mc/tunnel.py"):
            (base / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO / rel, base / rel)
        (base / "mcp" / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        (base / "mcp" / "constraints.txt").write_text("bleak<3\n", encoding="utf-8")
        (base / "webapp" / "mc").mkdir(parents=True)
        py = base / ".venv" / "bin" / "python"
        py.parent.mkdir(parents=True)
        py.write_text("#!/bin/sh\ncase \"$*\" in\n  *'import sys'*) echo '3 12';;\n  *) exit 0;;\nesac\n", encoding="utf-8")
        py.chmod(0o755)
        bin_dir = base / "bin"
        bin_dir.mkdir()
        for tool in ("node", "mkdir", "sh"):
            if not (bin_dir / tool).exists():
                (bin_dir / tool).symlink_to(shutil.which(tool))
        npm = bin_dir / "npm"
        npm.write_text("#!/bin/sh\ncase \"$1\" in\n  --version) echo 10.0.0;;\n  ci) mkdir -p node_modules;;\n"
                       "  run) mkdir -p dist; echo '<html></html>' > dist/index.html;;\nesac\n", encoding="utf-8")
        npm.chmod(0o755)
        cfd = bin_dir / "cloudflared"
        cfd.write_text(f"#!/bin/sh\necho 'cloudflared version {version} (built 2026-10-20-1200 UTC)'\n", encoding="utf-8")
        cfd.chmod(0o755)
        if not installed:
            cfd.unlink()
        home = base / "home"
        home.mkdir()
        # An hour old, and the release already "attempted": even a clock that stepped back cannot start an upgrade.
        stamp = int(time.time() * 1000) - 3600_000
        (home / "cloudflared.json").write_text(json.dumps(
            {"checked_at": stamp, "latest": version, "attempted": version, "attempted_at": stamp, "reason": "lag"}), encoding="utf-8")
        # Port 9 refuses connections: a fetch the cache did not prevent fails at once instead of reaching GitHub.
        env = {"PATH": str(bin_dir), "HOME": str(base), "BRX_MCP_HOME": str(home), "NO_COLOR": "1",
               "OPEN_BRX_CLOUDFLARED_API": "http://127.0.0.1:9/"}
        res = subprocess.run([str(bin_dir / "node"), str(base / "scripts" / "start.mjs"), "--setup-only", *extra_args],
                             cwd=base, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
        assert not list(bin_dir.glob("*.download")), "no upgrade may download anything"
        return res
    finally:
        shutil.rmtree(base, ignore_errors=True)


def test_the_cloudflared_step_reports_a_current_version():
    needs(NODE and os.name != "nt", "node on a POSIX shell")
    res = _cloudflared_run("2026.10.3")
    out = res.stdout + res.stderr
    assert res.returncode == 0, out
    assert "cloudflared 2026.10.3 is installed and up to date" in out, out
    assert "!!!" not in out
    assert "setup is complete" in out and "Mission Control opens in your browser" not in out


def test_the_cloudflared_step_is_loud_below_the_minimum():
    needs(NODE and os.name != "nt", "node on a POSIX shell")
    res = _cloudflared_run("2026.9.0")
    out = res.stdout + res.stderr
    assert res.returncode == 0, out
    assert "!!! cloudflared 2026.9.0 is older than 2026.10.2" in out, out
    assert "!!! The internet tunnel may stop working" in out
    assert "setup is complete" in out


def test_the_cloudflared_step_is_skipped_in_a_demo():
    needs(NODE and os.name != "nt", "node on a POSIX shell")
    out = _cloudflared_run("2026.9.0", ("--demo",)).stdout
    assert "skipped in a demo" in out and "!!!" not in out, out


def test_a_demo_skips_the_cloudflared_offer_when_it_is_missing():
    needs(NODE and os.name != "nt", "node on a POSIX shell")
    out = _cloudflared_run("2026.9.0", ("--demo",), installed=False).stdout
    assert "skipped in a demo" in out and "Install cloudflared?" not in out, out


_FW_APPS = ("ALF: total number of apps = 2 \n\n1 :  /opt/py/bin/python3.12\n\t ( Allow incoming connections )\n\n"
            "2 :  /Applications/Other.app\n\t ( Block incoming connections )\n")


def _firewall(state: dict, python: str) -> str:
    code = ("import {parseFirewall, firewallWarnings} from './scripts/lib/launcher.mjs';"
            "const s = parseFirewall(JSON.parse(process.argv[1]));"
            "console.log(JSON.stringify(firewallWarnings(s, process.argv[2])))")
    return _node_eval(code, json.dumps(state), python)


def test_the_mac_firewall_check_warns_only_when_phones_could_be_blocked():
    needs(NODE, "node")
    on = "Firewall is enabled. (State = 1)"
    off = "Firewall is disabled. (State = 0)"
    py = "/opt/py/bin/python3.12"
    assert _firewall({"globalState": on, "stealth": "Stealth mode disabled", "apps": _FW_APPS}, py) == "[]"
    assert "is not set to allow" in _firewall({"globalState": on, "stealth": "", "apps": _FW_APPS}, "/opt/py/bin/python3.13")
    assert "is not set to allow" in _firewall({"globalState": on, "stealth": "", "apps": _FW_APPS.replace("Allow", "Block")}, py)
    assert "Stealth mode is ON" in _firewall({"globalState": off, "stealth": "Stealth mode enabled", "apps": ""}, py)
    assert _firewall({"globalState": off, "stealth": "Stealth mode disabled", "apps": ""}, py) == "[]"
    assert _firewall({"globalState": "", "stealth": "", "apps": ""}, py) == "[]"   # unreadable output never warns


def test_the_mac_double_click_launcher_runs_start_sh_and_is_executable_in_git():
    # Finder runs a .command file only when its execute bit is set; git keeps that bit, and a lost one
    # turns the double-click into an "access privileges" error on the host's Mac.
    cmd = REPO / "Start Open BRX.command"
    src = cmd.read_text()
    assert src.startswith("#!/bin/sh\n")
    assert 'cd "$(dirname "$0")"' in src, "Finder starts the file in the home folder, not the repo"
    assert 'exec sh ./start.sh "$@"' in src
    git = shutil.which("git")
    needs(git, "git")
    mode = subprocess.run([git, "ls-files", "-s", cmd.name], cwd=REPO, capture_output=True, text=True).stdout
    needs(mode, "the launcher committed to git")
    assert mode.startswith("100755 "), f"not executable in git: {mode!r}"


def _no_ensurepip_run(*flags: str) -> tuple[str, str | None]:
    """Run start.mjs where a fake python3 refuses a plain `-m venv` (Debian or Ubuntu without python3-venv) and a
    local server stands in for bootstrap.pypa.io. The fake venv python records each get-pip.py run and fails pip, so
    a run ends at the pip install. Returns the output and what the venv recorded (None: get-pip.py never ran)."""
    import http.server
    import threading

    base = Path(tempfile.mkdtemp(prefix="brx-nopip-test-"))
    server = None
    try:
        for rel in ("scripts/start.mjs", "scripts/lib/launcher.mjs", "scripts/lib/bundles.mjs", "scripts/lib/cloudflared.mjs"):
            (base / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO / rel, base / rel)
        (base / "mcp").mkdir()
        (base / "mcp" / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        (base / "mcp" / "constraints.txt").write_text("bleak<3\n", encoding="utf-8")
        served = base / "served"
        served.mkdir()
        (served / "get-pip.py").write_text("# stand-in\n", encoding="utf-8")
        handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=str(served), **k)  # noqa: E731
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        bin_dir = base / "bin"
        bin_dir.mkdir()
        venv_py = bin_dir / "venv-python"
        venv_py.write_text("#!/bin/sh\ncase \"$*\" in\n  *'-m pip --version'*) exit 0;;\n  *get-pip.py*) cat \"$1\" >> \"$(dirname \"$0\")/../ran-get-pip\";;\n"
                           "  *'import sys'*) echo '3 12';;\n  *) exit 1;;\nesac\n", encoding="utf-8")
        venv_py.chmod(0o755)
        fake = bin_dir / "python3"
        fake.write_text("#!/bin/sh\ncase \"$*\" in\n  *'import sys'*) echo '3 12';;\n"
                        f"  *'-m venv --without-pip .venv'*) mkdir -p .venv/bin && cp {venv_py} .venv/bin/python;;\n"
                        "  *'-m venv .venv'*) echo 'ensurepip is not available' >&2; exit 1;;\n  *) exit 1;;\nesac\n",
                        encoding="utf-8")
        fake.chmod(0o755)
        for tool in ("node", "mkdir", "cp", "cat", "dirname"):
            (bin_dir / tool).symlink_to(shutil.which(tool))
        env = {"PATH": str(bin_dir), "HOME": str(base), "BRX_MCP_HOME": str(base / "home"), "NO_COLOR": "1",
               "OPEN_BRX_GET_PIP_URL": f"http://127.0.0.1:{server.server_address[1]}/get-pip.py"}
        res = subprocess.run([str(bin_dir / "node"), str(base / "scripts" / "start.mjs"), "--no-update", *flags], cwd=base,
                             env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
        ran = base / ".venv" / "ran-get-pip"
        assert not (base / ".venv" / "get-pip.py").exists(), "the downloaded script is removed after it ran"
        return res.stdout + res.stderr, ran.read_text(encoding="utf-8") if ran.exists() else None
    finally:
        if server:
            server.shutdown()
        shutil.rmtree(base, ignore_errors=True)


def test_a_python_without_ensurepip_stops_with_the_apt_line_and_runs_no_download():
    needs(NODE and os.name != "nt", "node on a POSIX shell")
    out, ran = _no_ensurepip_run()
    assert ran is None, "get-pip.py runs only when the host passes --get-pip"
    assert "Setup stopped: could not create the Python environment" in out, out
    assert "sudo apt install python3-venv" in out and "--get-pip" in out, out


def test_get_pip_makes_the_venv_without_ensurepip_and_names_the_url():
    needs(NODE and os.name != "nt", "node on a POSIX shell")
    out, ran = _no_ensurepip_run("--get-pip")
    assert ran == "# stand-in\n", out
    assert "--get-pip: running pip's installer from http://127.0.0.1:" in out, out
    assert "created .venv" in out and "ensurepip is not available" not in out, out
    assert "Setup stopped: pip could not install" in out, out


def test_the_console_drops_debug_lines_and_keeps_the_rest():
    """mc.mjs runs MC with -v so mc.log keeps DEBUG lines; the host's console shows them only with -v, also when a
    DEBUG line arrives in pieces."""
    from _node import run_node_json

    expr = ("import('./scripts/lib/launcher.mjs').then(({consoleFilter}) => { const runs = [false, true].map(show => {"
            " let out = ''; const f = consoleFilter(t => { out += t; }, show);"
            " f.push('2026-12-20 17:07:07.115 DEBUG brx.mc.netinfo: probe failed\\n2026-12-20 17:07:07.113 INFO brx');"
            " f.push('.mc: compiler\\n2026-12-20 17:07:08'); f.push('.001 DEB'); f.push('UG brx.mc: split\\nTraceback (most recent call last):\\n  File \"x.py\", line 1\\n    boom()\\nOSError: gone\\n  network changed\\n');"
            " f.push('Mission Control  http://h:8765/#tok=t \\nTraceback'); f.flush(); return out; });"
            " console.log(JSON.stringify(runs)); })")
    quiet, loud = run_node_json(expr, cwd=REPO)
    assert quiet == "2026-12-20 17:07:07.113 INFO brx.mc: compiler\nOSError: gone\n  network changed\nMission Control  http://h:8765/#tok=t \nTraceback", quiet
    assert "DEBUG brx.mc.netinfo" in loud and loud.endswith("Traceback"), loud
    assert "'-v'" in (REPO / "scripts" / "mc.mjs").read_text(), "mc.log must keep the DEBUG lines"


def test_test_all_installs_only_the_missing_npm_packages_its_jobs_need():
    from _node import run_node_json

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for d in ("app", "site", "webapp/mc"):
            (root / d).mkdir(parents=True)
        (root / ".package-lock.json").write_text("{}", encoding="utf-8")
        (root / "webapp" / "mc" / "node_modules").symlink_to(root)   # a worktree's link to a complete install counts
        (root / "site" / "node_modules").mkdir()                       # an interrupted npm ci: no .package-lock.json
        (root / "app" / "node_modules").symlink_to(root / "gone")      # a dead link
        expr = ("import('./scripts/lib/cache-plan.mjs').then(m => console.log(JSON.stringify(["
                f"m.missingNodeModules({json.dumps(tmp)}, [{{cwd: 'mcp'}}]),"
                f"m.missingNodeModules({json.dumps(tmp)}, [{{cwd: 'site', www: true}}]),"
                f"m.missingNodeModules({json.dumps(tmp)}, [{{cwd: 'app', dist: true}}, {{cwd: 'webapp/mc'}}])])))")
        assert run_node_json(expr, cwd=REPO) == [[], ["app", "site"], ["app"]]
        (root / ".package-lock.json").unlink()                         # the link's target is now incomplete
        assert run_node_json(expr, cwd=REPO)[2] == ["app", "webapp/mc"]


def test_no_package_manager_is_pinned_at_the_root():
    """npm is enough (F-onboarding 2026-12-20): a `packageManager` field makes corepack demand one tool, and the root
    has no dependencies to lock."""
    package = json.loads((REPO / "package.json").read_text(encoding="utf-8"))
    assert "packageManager" not in package
    tracked = subprocess.run(["git", "ls-files", "pnpm-lock.yaml", "package-lock.json", "yarn.lock"], cwd=REPO,
                             capture_output=True, text=True, check=True).stdout.split()
    assert tracked == [], f"the root has no dependencies, so it keeps no lockfile: {tracked}"
