"""T7.2: deterministic root-cause baseline ranker."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from test_agent_tools import _write

from rankguard.agent.baseline import explain_baseline, rank_files
from rankguard.agent.tools import RepoSandbox
from rankguard.models import Finding, Severity

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import eval_llm  # noqa: E402

TWO_FILE_DIFF = """diff --git a/site/lib/util.js b/site/lib/util.js
--- a/site/lib/util.js
+++ b/site/lib/util.js
@@ -1,2 +1,2 @@
-export const x = 1;
+export const x = 2;
diff --git a/site/app/products/[slug]/page.js b/site/app/products/[slug]/page.js
--- a/site/app/products/[slug]/page.js
+++ b/site/app/products/[slug]/page.js
@@ -12,3 +12,3 @@
-      canonical: `${SITE_URL}/products/${product.slug}`,
+      canonical: `${SITE_URL}/products/widget-a`,
"""

ROBOTS_DIFF = """diff --git a/site/app/page.js b/site/app/page.js
--- a/site/app/page.js
+++ b/site/app/page.js
@@ -1,1 +1,1 @@
-// hello
+// hello there
diff --git a/site/app/robots.js b/site/app/robots.js
--- a/site/app/robots.js
+++ b/site/app/robots.js
@@ -3,1 +3,2 @@
+      disallow: "/blog/",
"""


@pytest.fixture
def repo(tmp_path) -> Path:
    root = tmp_path / "repo"
    _write(root, "site/app/layout.js", "export default function L() {}\n")
    _write(root, "site/app/page.js", "// hello there\n")
    _write(root, "site/app/robots.js", "export default function robots() {}\n")
    _write(root, "site/app/products/[slug]/page.js", "export default function P() {}\n")
    _write(root, "site/lib/util.js", "export const x = 2;\n")
    return root


def _finding(rule_id, path):
    return Finding(rule_id=rule_id, page_path=path, severity=Severity.CRITICAL, message="m")


def test_route_and_field_match_ranks_culprit_first(repo):
    sb = RepoSandbox(repo, TWO_FILE_DIFF)
    ranked = rank_files(_finding("canonical_changed", "/products/widget-b"), sb)
    assert ranked[0][0] == "site/app/products/[slug]/page.js"
    assert ranked[0][1] >= 5
    assert ranked[1] == ("site/lib/util.js", 0, [])


def test_glob_page_path_and_robots_special_file(repo):
    sb = RepoSandbox(repo, ROBOTS_DIFF)
    rc = explain_baseline(_finding("robots_txt_blocked", "/blog/*"), sb)
    assert rc.suspected_files[0].path == "site/app/robots.js"
    assert rc.suspected_files[0].line == 3
    assert rc.source == "baseline"
    assert "robots.js" in rc.explanation


def test_empty_diff(repo):
    rc = explain_baseline(_finding("title_changed", "/"), RepoSandbox(repo, ""))
    assert rc.suspected_files == []


def test_score_ranking():
    assert eval_llm.score_ranking(["a", "b"], ["a"]) == (True, True)
    assert eval_llm.score_ranking(["b", "c", "a"], ["a"]) == (False, True)
    assert eval_llm.score_ranking(["b", "c", "d", "a"], ["a"]) == (False, False)
    assert eval_llm.score_ranking([], ["a"]) == (False, False)


def test_run_baseline_eval_counts(repo):
    sb = RepoSandbox(repo, TWO_FILE_DIFF)
    cases = [
        (
            "a",
            _finding("canonical_changed", "/products/x"),
            sb,
            ["site/app/products/[slug]/page.js"],
        ),
        ("b", _finding("canonical_changed", "/products/x"), sb, ["site/lib/util.js"]),
        ("c", None, sb, ["x"]),
    ]
    r = eval_llm.run_baseline_eval(cases)
    assert (r["top1"], r["top3"], r["total"]) == (1, 2, 3)
    assert r["multi_file_cases"] == 2
