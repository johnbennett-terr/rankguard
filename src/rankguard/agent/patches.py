"""Patch validation for root-cause suggestions.

`check_patch` runs `git apply --check` against the head checkout: nothing
is written to the working tree. Patches that fail are dropped (the
explanation is kept). Applying for real happens only in the eval, inside a
throw-away worktree (scripts/eval_llm.py).
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

GIT_TIMEOUT_S = 20
MAX_PATCH_BYTES = 100_000


def _looks_like_patch(patch: str) -> bool:
    return ("--- " in patch and "+++ " in patch and "@@" in patch) or patch.startswith("diff --git")


def check_patch(patch: str, repo_path: str | Path) -> tuple[bool, str]:
    """(ok, message) for `git apply --check` of `patch` in `repo_path`."""
    if not patch or not patch.strip():
        return False, "empty patch"
    if len(patch.encode("utf-8")) > MAX_PATCH_BYTES:
        return False, "patch too large"
    if not _looks_like_patch(patch):
        return False, "not a unified diff"
    text = patch if patch.endswith("\n") else patch + "\n"
    with tempfile.NamedTemporaryFile(
        "w", suffix=".patch", delete=False, encoding="utf-8", newline="\n"
    ) as fh:
        fh.write(text)
        patch_file = fh.name
    try:
        result = subprocess.run(
            ["git", "apply", "--check", "--recount", "--whitespace=nowarn", patch_file],
            cwd=str(repo_path),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=GIT_TIMEOUT_S,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"git apply failed to run: {type(exc).__name__}"
    finally:
        Path(patch_file).unlink(missing_ok=True)
    if result.returncode == 0:
        return True, "ok"
    return False, (result.stderr or result.stdout).strip()[:300]


def apply_patch(patch: str, repo_path: str | Path) -> tuple[bool, str]:
    """Really apply (eval only - call on a throw-away worktree)."""
    ok, msg = check_patch(patch, repo_path)
    if not ok:
        return ok, msg
    text = patch if patch.endswith("\n") else patch + "\n"
    result = subprocess.run(
        ["git", "apply", "--recount", "--whitespace=nowarn", "-"],
        cwd=str(repo_path),
        input=text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=GIT_TIMEOUT_S,
    )
    return result.returncode == 0, (result.stderr or "ok").strip()[:300]


def validator_for(repo_path: str | Path):
    """A `validate_patch` callable for root_cause.explain()."""
    return lambda patch: check_patch(patch, repo_path)[0]
