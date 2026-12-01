"""T7.4: `git apply --check` patch validation on a throw-away git repo."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import uuid
from pathlib import Path

import pytest

from rankguard.agent.patches import apply_patch, check_patch, validator_for


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
    ).stdout


def _rmtree(path: Path) -> None:
    def make_writable(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)

    shutil.rmtree(path, onexc=make_writable)


@pytest.fixture
def repo(request) -> Path:
    # Kept inside the project's .work/ (gitignored), not the system temp dir:
    # this session never creates or touches git repos outside the project folder.
    root = Path(__file__).parent.parent / ".work" / "pytest-patch-repos" / uuid.uuid4().hex
    root.mkdir(parents=True)
    request.addfinalizer(lambda: _rmtree(root))
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "t@example.invalid")
    _git(root, "config", "user.name", "t")
    page = root / "app" / "page.js"
    page.parent.mkdir()
    page.write_text(
        'export const metadata = {\n  title: "Shop Now",\n  description: "Widget B",\n};\n',
        encoding="utf-8",
    )
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "init")
    return root


GOOD = """--- a/app/page.js
+++ b/app/page.js
@@ -1,4 +1,4 @@
 export const metadata = {
-  title: "Shop Now",
+  title: "Widget B",
   description: "Widget B",
 };
"""

WRONG_CONTEXT = GOOD.replace(" export const metadata = {", " export const somethingElse = {")


def test_good_patch_checks_without_touching_files(repo):
    ok, msg = check_patch(GOOD, repo)
    assert ok, msg
    assert 'title: "Shop Now"' in (repo / "app" / "page.js").read_text(encoding="utf-8")
    assert _git(repo, "status", "--porcelain") == ""


def test_bad_context_rejected(repo):
    ok, msg = check_patch(WRONG_CONTEXT, repo)
    assert not ok and msg


@pytest.mark.parametrize("bad", ["", "   ", "please change the title", "x" * 200_001])
def test_non_patches_rejected(repo, bad):
    assert check_patch(bad, repo)[0] is False


def test_patch_for_missing_file_rejected(repo):
    assert check_patch(GOOD.replace("app/page.js", "app/nope.js"), repo)[0] is False


def test_patch_escaping_repo_rejected(repo):
    escaping = GOOD.replace("a/app/page.js", "a/../outside.js").replace(
        "b/app/page.js", "b/../outside.js"
    )
    assert check_patch(escaping, repo)[0] is False


def test_missing_trailing_newline_tolerated(repo):
    assert check_patch(GOOD.rstrip("\n"), repo)[0]


def test_apply_patch_really_applies(repo):
    ok, _ = apply_patch(GOOD, repo)
    assert ok
    assert 'title: "Widget B"' in (repo / "app" / "page.js").read_text(encoding="utf-8")


def test_validator_for(repo):
    v = validator_for(repo)
    assert v(GOOD) is True
    assert v(WRONG_CONTEXT) is False
