"""Manage worktree-based baseline/variant builds of fixtures/site for local diffing.

Commands (run with `uv run python scripts/fixture.py <command> ...`):
    prepare <variant>        Build one variant into .work/<variant> (worktree + npm ci + npm build).
    up <variant> [--port N]  Prepare baseline + variant, serve baseline on :3000 and
                              variant on :N (default 3001), wait for both to answer 200 on /.
    down                     Stop servers started by `up`.
    check                    Prepare every known variant and report which fail.

"master" is the special baseline variant (built from the master branch itself).
Every other variant name is a slug under fixtures/regressions/<slug>/, built from
the regression/<slug> branch.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK_DIR = ROOT / ".work"
REGRESSIONS_DIR = ROOT / "fixtures" / "regressions"
SITE_SUBDIR = Path("fixtures") / "site"
PIDS_FILE = WORK_DIR / "pids.json"
LOGS_DIR = WORK_DIR / "logs"

IS_WINDOWS = sys.platform == "win32"


def npm_exe() -> str:
    return "npm.cmd" if IS_WINDOWS else "npm"


def npx_exe() -> str:
    return "npx.cmd" if IS_WINDOWS else "npx"


def known_variant_slugs() -> list[str]:
    if not REGRESSIONS_DIR.exists():
        return []
    return sorted(p.name for p in REGRESSIONS_DIR.iterdir() if p.is_dir())


def branch_for(variant: str) -> str:
    return "master" if variant == "master" else f"regression/{variant}"


def worktree_dir(variant: str) -> Path:
    return WORK_DIR / variant


def site_dir(variant: str) -> Path:
    return worktree_dir(variant) / SITE_SUBDIR


def run_git(*args: str, cwd: Path = ROOT, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=check,
    )


def branch_sha(branch: str) -> str:
    return run_git("rev-parse", branch).stdout.strip()


def ensure_worktree(variant: str, branch: str) -> None:
    wt = worktree_dir(variant)
    if wt.exists():
        return
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    run_git("worktree", "add", "--detach", str(wt), branch)


def sync_worktree(variant: str, sha: str) -> None:
    run_git("checkout", "--detach", sha, cwd=worktree_dir(variant))


def prepare(variant: str, force: bool = False) -> bool:
    """Build one variant's fixtures/site into .work/<variant>. Returns True on success."""
    branch = branch_for(variant)
    try:
        sha = branch_sha(branch)
    except subprocess.CalledProcessError:
        print(f"[{variant}] ERROR: branch {branch!r} does not exist")
        return False

    ensure_worktree(variant, branch)
    sync_worktree(variant, sha)

    built_marker = worktree_dir(variant) / ".built"
    if not force and built_marker.exists() and built_marker.read_text().strip() == sha:
        print(f"[{variant}] up to date at {sha[:8]}, skipping install/build")
        return True

    site = site_dir(variant)
    npm = npm_exe()

    run_opts = dict(capture_output=True, text=True, encoding="utf-8", errors="replace")

    print(f"[{variant}] npm ci --prefer-offline ...")
    result = subprocess.run([npm, "ci", "--prefer-offline"], cwd=site, **run_opts)
    if result.returncode != 0:
        print(f"[{variant}] npm ci failed, falling back to npm install")
        result = subprocess.run([npm, "install"], cwd=site, **run_opts)
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr, file=sys.stderr)
        print(f"[{variant}] ERROR: npm install failed")
        return False

    print(f"[{variant}] npm run build ...")
    result = subprocess.run([npm, "run", "build"], cwd=site, **run_opts)
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr, file=sys.stderr)
        print(f"[{variant}] ERROR: npm run build failed")
        return False

    built_marker.write_text(sha)
    print(f"[{variant}] built OK at {sha[:8]}")
    return True


def wait_for_http_200(url: str, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                if resp.status == 200:
                    return True
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(0.5)
    return False


def port_in_use(port: int) -> bool:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def start_server(variant: str, port: int) -> subprocess.Popen:
    # A stale server on the port would answer the health check and get
    # diffed instead of `variant` (happened once: every head snapshot was
    # a leftover noindex-added server). Refuse instead of guessing.
    if port_in_use(port):
        raise RuntimeError(
            f"port {port} is already in use (stale server? try `fixture.py down`); "
            f"not starting {variant}"
        )
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOGS_DIR / f"{variant}.log"
    log_file = open(log_path, "w", encoding="utf-8")
    kwargs: dict = {}
    if IS_WINDOWS:
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(
        [npx_exe(), "next", "start", "-p", str(port)],
        cwd=site_dir(variant),
        stdout=log_file,
        stderr=subprocess.STDOUT,
        **kwargs,
    )


def load_pids() -> dict:
    if not PIDS_FILE.exists():
        return {}
    return json.loads(PIDS_FILE.read_text())


def save_pids(pids: dict) -> None:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    PIDS_FILE.write_text(json.dumps(pids, indent=2))


def kill_pid(pid: int) -> None:
    if IS_WINDOWS:
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    else:
        import os
        import signal

        try:
            os.killpg(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass


def cmd_prepare(args: argparse.Namespace) -> int:
    ok = prepare(args.variant, force=args.force)
    return 0 if ok else 1


def cmd_up(args: argparse.Namespace) -> int:
    if args.variant == "master":
        print("ERROR: 'master' is the baseline, pass a regression/control slug instead")
        return 1

    if not prepare("master") or not prepare(args.variant):
        print("ERROR: prepare failed, aborting up")
        return 1

    pids = load_pids()
    base_proc = start_server("master", args.baseline_port)
    var_proc = start_server(args.variant, args.port)

    base_ok = wait_for_http_200(f"http://localhost:{args.baseline_port}/", args.timeout)
    var_ok = wait_for_http_200(f"http://localhost:{args.port}/", args.timeout)

    pids["master"] = {"pid": base_proc.pid, "port": args.baseline_port}
    pids[args.variant] = {"pid": var_proc.pid, "port": args.port}
    save_pids(pids)

    if not (base_ok and var_ok):
        print("ERROR: server(s) did not come up in time, see .work/logs/*.log")
        return 1

    print(f"baseline (master) serving on :{args.baseline_port}")
    print(f"{args.variant} serving on :{args.port}")
    return 0


def cmd_down(_args: argparse.Namespace) -> int:
    pids = load_pids()
    if not pids:
        print("nothing to stop")
        return 0
    for name, info in pids.items():
        print(f"stopping {name} (pid {info['pid']}, port {info['port']})")
        kill_pid(info["pid"])
    PIDS_FILE.unlink(missing_ok=True)
    return 0


def cmd_check(_args: argparse.Namespace) -> int:
    variants = ["master", *known_variant_slugs()]
    results = {v: prepare(v) for v in variants}
    print("\n--- fixture.py check summary ---")
    failed = [v for v, ok in results.items() if not ok]
    for v, ok in results.items():
        print(f"{'OK  ' if ok else 'FAIL'} {v}")
    if failed:
        print(f"\n{len(failed)} variant(s) failed: {', '.join(failed)}")
        return 1
    print(f"\nall {len(variants)} variants built OK")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_prepare = sub.add_parser("prepare", help="build one variant")
    p_prepare.add_argument("variant")
    p_prepare.add_argument("--force", action="store_true", help="rebuild even if cached")
    p_prepare.set_defaults(func=cmd_prepare)

    p_up = sub.add_parser("up", help="serve baseline + one variant")
    p_up.add_argument("variant")
    p_up.add_argument("--port", type=int, default=3001)
    p_up.add_argument("--baseline-port", type=int, default=3000)
    p_up.add_argument("--timeout", type=float, default=60.0)
    p_up.set_defaults(func=cmd_up)

    p_down = sub.add_parser("down", help="stop servers started by up")
    p_down.set_defaults(func=cmd_down)

    p_check = sub.add_parser("check", help="prepare every known variant")
    p_check.set_defaults(func=cmd_check)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
