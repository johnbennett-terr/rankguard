"""T7.1: sandboxed read-only agent tools + Next.js App Router map_route."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from rankguard.agent.tools import (
    MAX_GREP_MATCHES,
    MAX_READ_LINES,
    TOOL_SPECS,
    RepoSandbox,
    SandboxError,
    call_tool,
    parse_unified_diff,
)

DIFF = """diff --git a/site/app/products/[slug]/page.js b/site/app/products/[slug]/page.js
index 1111111..2222222 100644
--- a/site/app/products/[slug]/page.js
+++ b/site/app/products/[slug]/page.js
@@ -10,7 +10,7 @@ export function generateMetadata({ params }) {
   return {
     title: product.name,
-      canonical: `${SITE_URL}/products/${product.slug}`,
+      canonical: `${SITE_URL}/products/widget-a`,
   };
diff --git a/site/lib/data.js b/site/lib/data.js
index 3333333..4444444 100644
--- a/site/lib/data.js
+++ b/site/lib/data.js
@@ -1,3 +1,4 @@
 export const products = {};
+export const extra = 1;
"""


def _write(root: Path, rel: str, text: str = "") -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


@pytest.fixture
def repo(tmp_path) -> Path:
    root = tmp_path / "repo"
    _write(root, "site/next.config.js", "module.exports = {};\n")
    _write(root, "site/lib/data.js", "export const products = {};\n")
    _write(root, "site/lib/site.js", "export const SITE_URL = 'x';\n")
    _write(
        root,
        "site/app/layout.js",
        'import { SITE_URL } from "../lib/site";\nexport default function L() {}\n',
    )
    _write(root, "site/app/page.js", "export default function Home() {}\n")
    _write(root, "site/app/robots.js", "export default function robots() {}\n")
    _write(root, "site/app/sitemap.js", "export default function sitemap() {}\n")
    _write(
        root,
        "site/app/products/[slug]/page.js",
        'import { products } from "../../../lib/data";\n'
        'import { SITE_URL } from "../../../lib/site";\n'
        + "".join(f"// line {i}\n" for i in range(3, 400)),
    )
    _write(root, "site/app/products/page.js", "export default function P() {}\n")
    _write(root, "site/app/(marketing)/about/page.js", "export default function A() {}\n")
    _write(root, "site/app/blog/layout.js", "export default function BL() {}\n")
    _write(root, "site/app/blog/[slug]/page.js", "export default function Post() {}\n")
    _write(root, "site/app/docs/[...slug]/page.js", "export default function Docs() {}\n")
    _write(root, "site/node_modules/pkg/index.js", "canonical secret vendored\n")
    (tmp_path / "outside.txt").write_text("TOP SECRET OUTSIDE", encoding="utf-8")
    return root


@pytest.fixture
def sb(repo) -> RepoSandbox:
    return RepoSandbox(repo, DIFF)


# ---------------------------------------------------------------- path sandbox


@pytest.mark.parametrize(
    "bad",
    [
        "../outside.txt",
        "site/../../outside.txt",
        "site/app/../../../outside.txt",
        "..\\outside.txt",
        "/etc/passwd",
        "\\Windows\\win.ini",
        "C:/Windows/win.ini",
        "C:\\Windows\\win.ini",
        "c:outside.txt",
        "~/.ssh/id_rsa",
        "",
        "   ",
        "site/\x00/page.js",
    ],
)
def test_resolve_rejects_escapes(sb, bad):
    with pytest.raises(SandboxError):
        sb.resolve(bad)
    assert call_tool(sb, "read_file", {"path": bad}).startswith("error:")


def test_absolute_path_inside_repo_is_still_rejected(sb, repo):
    with pytest.raises(SandboxError):
        sb.resolve(str(repo / "site" / "lib" / "data.js"))


def test_symlink_out_of_repo_is_rejected(sb, repo, tmp_path):
    link = repo / "site" / "leak.txt"
    try:
        os.symlink(tmp_path / "outside.txt", link)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not permitted on this machine")
    with pytest.raises(SandboxError):
        sb.read_file("site/leak.txt")
    assert all("TOP SECRET" not in m["text"] for m in sb.grep_repo("SECRET"))


def test_symlinked_dir_out_of_repo_is_not_walked(sb, repo, tmp_path):
    outside_dir = tmp_path / "outdir"
    outside_dir.mkdir()
    (outside_dir / "x.js").write_text("TOP SECRET DIR", encoding="utf-8")
    try:
        os.symlink(outside_dir, repo / "site" / "linkdir", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not permitted on this machine")
    assert sb.grep_repo("TOP SECRET") == []
    with pytest.raises(SandboxError):
        sb.read_file("site/linkdir/x.js")


def test_backslash_relative_path_inside_repo_ok(sb):
    assert "lines 1-1 of 1" in sb.read_file("site\\lib\\data.js")


def test_repo_root_must_exist(tmp_path):
    with pytest.raises(FileNotFoundError):
        RepoSandbox(tmp_path / "nope")


# ---------------------------------------------------------------- diff tools


def test_parse_unified_diff_counts():
    files = parse_unified_diff(DIFF)
    assert list(files) == ["site/app/products/[slug]/page.js", "site/lib/data.js"]
    page = files["site/app/products/[slug]/page.js"]
    assert (page.added, page.removed, len(page.hunks)) == (1, 1, 1)
    assert files["site/lib/data.js"].added == 1


def test_list_changed_files_and_get_file_diff(sb):
    changed = json.loads(call_tool(sb, "list_changed_files", {}))
    assert changed[0] == {
        "path": "site/app/products/[slug]/page.js",
        "added": 1,
        "removed": 1,
        "hunks": 1,
    }
    hunk = call_tool(sb, "get_file_diff", {"path": "site/app/products/[slug]/page.js"})
    assert "+      canonical: `${SITE_URL}/products/widget-a`," in hunk
    assert call_tool(sb, "get_file_diff", {"path": "site/app/page.js"}).startswith("error:")
    assert call_tool(sb, "get_file_diff", {"path": "../x"}).startswith("error:")


# ---------------------------------------------------------------- read / grep


def test_read_file_caps_at_200_lines(sb):
    out = sb.read_file("site/app/products/[slug]/page.js", 1, 10_000)
    header, *lines = out.splitlines()
    assert len(lines) == MAX_READ_LINES
    assert header.endswith("of 399")
    assert lines[0].startswith("1: import")


def test_read_file_window(sb):
    out = sb.read_file("site/app/products/[slug]/page.js", 50, 52)
    assert out.splitlines()[1:] == ["50: // line 50", "51: // line 51", "52: // line 52"]


def test_read_file_not_a_file(sb):
    assert call_tool(sb, "read_file", {"path": "site/app"}).startswith("error:")


def test_grep_caps_and_skips_vendored(sb):
    matches = sb.grep_repo("line")
    assert len(matches) == MAX_GREP_MATCHES
    assert all("node_modules" not in m["path"] for m in sb.grep_repo("vendored"))


def test_grep_glob_and_bad_regex(sb):
    hits = sb.grep_repo("SITE_URL", "**/lib/*.js")
    assert [h["path"] for h in hits] == ["site/lib/site.js"]
    assert call_tool(sb, "grep_repo", {"pattern": "("}).startswith("error: invalid regex")
    assert call_tool(sb, "grep_repo", {"pattern": "x", "glob": "../*"}).startswith("error:")


# ---------------------------------------------------------------- map_route


def test_map_route_dynamic_product(sb):
    r = sb.map_route("/products/widget-b")
    assert r["page_files"] == ["site/app/products/[slug]/page.js"]
    assert r["layouts"] == ["site/app/layout.js"]
    assert "site/next.config.js" in r["config_files"]
    assert {"site/app/robots.js", "site/app/sitemap.js"} <= set(r["special_files"])
    assert {"site/lib/data.js", "site/lib/site.js"} <= set(r["imported_modules"])


def test_map_route_literal_beats_nothing_and_root(sb):
    assert sb.map_route("/products")["page_files"] == ["site/app/products/page.js"]
    assert sb.map_route("/")["page_files"] == ["site/app/page.js"]


def test_map_route_route_group_and_nested_layout(sb):
    assert sb.map_route("/about")["page_files"] == ["site/app/(marketing)/about/page.js"]
    r = sb.map_route("/blog/hello-world")
    assert r["page_files"] == ["site/app/blog/[slug]/page.js"]
    assert r["layouts"] == ["site/app/layout.js", "site/app/blog/layout.js"]


def test_map_route_catch_all(sb):
    r = sb.map_route("/docs/a/b/c")
    assert r["page_files"] == ["site/app/docs/[...slug]/page.js"]


def test_map_route_unknown_path_and_bad_input(sb):
    assert sb.map_route("/nope/nothing")["page_files"] == []
    assert call_tool(sb, "map_route", {"page_path": "products"}).startswith("error:")


def test_map_route_on_real_fixture_site():
    repo = Path(__file__).parent.parent
    r = RepoSandbox(repo).map_route("/products/widget-a")
    assert r["page_files"] == ["fixtures/site/app/products/[slug]/page.js"]
    assert "fixtures/site/lib/data.js" in r["imported_modules"]
    assert "fixtures/site/next.config.js" in r["config_files"]


# ---------------------------------------------------------------- snapshot + specs


def test_get_snapshot(repo):
    from test_rules.conftest import make_page, make_site

    base = make_site({"/p": make_page("/p", canonical="https://x/p")})
    head = make_site({"/p": make_page("/p", canonical="https://x/q")})
    sb = RepoSandbox(repo, "", base, head)
    assert sb.get_snapshot("/p", "base", "canonical") == "https://x/p"
    assert (
        call_tool(sb, "get_snapshot", {"page_path": "/p", "side": "head", "field": "canonical"})
        == "https://x/q"
    )
    assert call_tool(
        sb, "get_snapshot", {"page_path": "/p", "side": "x", "field": "title"}
    ).startswith("error:")
    assert call_tool(
        sb, "get_snapshot", {"page_path": "/p", "side": "head", "field": "__dict__"}
    ).startswith("error:")
    assert sb.get_snapshot("/missing", "head", "title") is None


def test_unknown_tool_and_specs(sb):
    assert call_tool(sb, "run_shell", {"cmd": "rm -rf /"}).startswith("error: unknown tool")
    names = {t.name for t in TOOL_SPECS}
    assert names == {
        "list_changed_files",
        "get_file_diff",
        "read_file",
        "grep_repo",
        "map_route",
        "get_snapshot",
    }
