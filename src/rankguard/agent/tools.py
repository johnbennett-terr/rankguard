"""Read-only tools for the Phase 7 root-cause agent, sandboxed to one repo.

Every path an LLM hands us goes through `RepoSandbox.resolve`, which
rejects absolute paths, drive letters, `..` escapes and symlinks that
resolve outside the repository. There is no shell and no network here;
the only way to touch the filesystem is read_file / grep_repo /
map_route, all read-only and size-capped.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from rankguard.llm.client import ToolSpec
from rankguard.models import SiteSnapshot

MAX_READ_LINES = 200
MAX_FILE_BYTES = 512_000
MAX_GREP_MATCHES = 50
MAX_GREP_LINE_CHARS = 300
MAX_DIFF_CHARS = 12_000
SKIP_DIRS = {".git", "node_modules", ".next", ".work", ".venv", "__pycache__", "out", "dist"}
JS_EXTS = (".js", ".jsx", ".ts", ".tsx", ".mjs")

SNAPSHOT_FIELDS = (
    "status_code",
    "title",
    "meta_description",
    "canonical",
    "robots_meta",
    "x_robots_tag",
    "h1s",
    "hreflang",
    "structured_data",
    "structured_data_errors",
    "internal_links",
    "redirect_chain",
    "word_count_raw",
    "main_text",
)


class SandboxError(ValueError):
    """A path or argument the agent may not use."""


# --------------------------------------------------------------------------- diff parsing


@dataclass
class FileDiff:
    path: str
    added: int = 0
    removed: int = 0
    hunks: list[str] = field(default_factory=list)
    text: str = ""


_DIFF_HEADER = re.compile(r"^diff --git a/(.+?) b/(.+)$")


def parse_unified_diff(diff_text: str) -> dict[str, FileDiff]:
    """`git diff` output -> {path: FileDiff}. Paths are repo-relative, posix."""
    files: dict[str, FileDiff] = {}
    current: FileDiff | None = None
    lines: list[str] = []

    def flush():
        if current is not None:
            current.text = "\n".join(lines) + "\n"
            files[current.path] = current

    for line in diff_text.splitlines():
        m = _DIFF_HEADER.match(line)
        if m:
            flush()
            current = FileDiff(path=m.group(2))
            lines = [line]
            continue
        if current is None:
            continue
        lines.append(line)
        if line.startswith("+++ ") and line[4:] != "/dev/null":
            current.path = line[4:].removeprefix("b/")
        elif line.startswith("@@"):
            current.hunks.append(line)
        elif line.startswith("+") and not line.startswith("+++"):
            current.added += 1
        elif line.startswith("-") and not line.startswith("---"):
            current.removed += 1
    flush()
    return files


# --------------------------------------------------------------------------- sandbox


class RepoSandbox:
    def __init__(
        self,
        repo_path: str | Path,
        diff_text: str = "",
        base_site: SiteSnapshot | None = None,
        head_site: SiteSnapshot | None = None,
    ):
        self.root = Path(repo_path).resolve(strict=True)
        if not self.root.is_dir():
            raise SandboxError(f"repo_path is not a directory: {repo_path}")
        self.diff = parse_unified_diff(diff_text)
        self.base_site = base_site
        self.head_site = head_site

    # -- paths ---------------------------------------------------------------
    def resolve(self, path: str) -> Path:
        """Repo-relative path -> absolute Path inside the repo, or SandboxError."""
        if not isinstance(path, str) or not path.strip():
            raise SandboxError("path must be a non-empty string")
        raw = path.strip().replace("\\", "/")
        if "\x00" in raw:
            raise SandboxError("path contains a NUL byte")
        if raw.startswith("/") or re.match(r"^[A-Za-z]:", raw) or raw.startswith("~"):
            raise SandboxError(f"absolute paths are not allowed: {path}")
        if ".." in PurePosixPath(raw).parts:
            raise SandboxError(f"'..' is not allowed in paths: {path}")
        candidate = (self.root / raw).resolve(strict=False)
        if candidate != self.root and not candidate.is_relative_to(self.root):
            raise SandboxError(f"path escapes the repository: {path}")
        return candidate

    def rel(self, p: Path) -> str:
        return p.resolve().relative_to(self.root).as_posix()

    def _walk(self, start: Path):
        """Files under start, skipping vendored/build dirs and anything that
        resolves outside the repo (symlinks)."""
        stack = [start]
        while stack:
            d = stack.pop()
            try:
                entries = sorted(d.iterdir())
            except OSError:
                continue
            for e in entries:
                if e.name in SKIP_DIRS:
                    continue
                try:
                    real = e.resolve(strict=True)
                except OSError:
                    continue
                if not real.is_relative_to(self.root):
                    continue
                if e.is_dir():
                    stack.append(e)
                elif e.is_file():
                    yield e

    # -- tools ---------------------------------------------------------------
    def list_changed_files(self) -> list[dict]:
        return [
            {"path": f.path, "added": f.added, "removed": f.removed, "hunks": len(f.hunks)}
            for f in self.diff.values()
        ]

    def get_file_diff(self, path: str) -> str:
        self.resolve(path)  # same path rules, even though we only read the diff
        key = path.strip().replace("\\", "/")
        f = self.diff.get(key)
        if f is None:
            raise SandboxError(f"{path} is not in the PR diff")
        return f.text[:MAX_DIFF_CHARS]

    def read_file(self, path: str, start: int = 1, end: int | None = None) -> str:
        p = self.resolve(path)
        if not p.is_file():
            raise SandboxError(f"not a file: {path}")
        if p.stat().st_size > MAX_FILE_BYTES:
            raise SandboxError(f"file too large to read: {path}")
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            raise SandboxError(f"not a text file: {path}") from None
        start = max(1, int(start or 1))
        end = int(end) if end else start + MAX_READ_LINES - 1
        end = min(end, start + MAX_READ_LINES - 1, len(lines))
        body = "\n".join(f"{i}: {lines[i - 1]}" for i in range(start, end + 1))
        return f"{self.rel(p)} lines {start}-{end} of {len(lines)}\n{body}"

    def grep_repo(self, pattern: str, glob: str = "**/*") -> list[dict]:
        try:
            rx = re.compile(pattern)
        except re.error as exc:
            raise SandboxError(f"invalid regex: {exc}") from None
        glob = (glob or "**/*").replace("\\", "/")
        if glob.startswith("/") or ".." in PurePosixPath(glob).parts:
            raise SandboxError("glob must be repo-relative")
        matches: list[dict] = []
        for p in self._walk(self.root):
            rel = self.rel(p)
            if not (PurePosixPath(rel).match(glob) or glob in ("**/*", "*")):
                continue
            try:
                if p.stat().st_size > MAX_FILE_BYTES:
                    continue
                text = p.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            for n, line in enumerate(text.splitlines(), start=1):
                if rx.search(line):
                    matches.append({"path": rel, "line": n, "text": line[:MAX_GREP_LINE_CHARS]})
                    if len(matches) >= MAX_GREP_MATCHES:
                        return matches
        return matches

    def map_route(self, page_path: str) -> dict:
        return map_route(self, page_path)

    def get_snapshot(self, page_path: str, side: str, field_name: str) -> Any:
        if side not in ("base", "head"):
            raise SandboxError("side must be 'base' or 'head'")
        if field_name not in SNAPSHOT_FIELDS:
            raise SandboxError(f"field must be one of {', '.join(SNAPSHOT_FIELDS)}")
        site = self.base_site if side == "base" else self.head_site
        if site is None:
            raise SandboxError("no snapshot available")
        page = site.pages.get(page_path)
        if page is None:
            return None
        value = getattr(page, field_name)
        if field_name == "structured_data":
            return [b.model_dump() for b in value]
        if field_name == "main_text" and value:
            return value[:2000]
        return value


# --------------------------------------------------------------------------- map_route


_ROUTE_FILES = ("page", "route")
_SPECIAL_FILES = ("robots", "sitemap", "not-found", "middleware")


def find_app_dirs(sb: RepoSandbox) -> list[Path]:
    """Next.js App Router roots: directories named `app` (or `src/app`)
    that contain a root layout."""
    roots = []
    for p in sb._walk(sb.root):
        if p.parent.name == "app" and p.stem == "layout" and p.suffix in JS_EXTS:
            roots.append(p.parent)
    return sorted(set(roots))


def _find_file(directory: Path, stem: str) -> Path | None:
    for ext in JS_EXTS:
        p = directory / f"{stem}{ext}"
        if p.is_file():
            return p
    return None


def _match_segment(directory: Path, segment: str) -> list[Path]:
    """Child directories of `directory` that can serve URL `segment`:
    literal, dynamic [x], catch-all [...x] / [[...x]], or through a (group)."""
    out: list[Path] = []
    try:
        children = [c for c in directory.iterdir() if c.is_dir()]
    except OSError:
        return out
    literal = [c for c in children if c.name == segment]
    dynamic = [c for c in children if re.fullmatch(r"\[[^.\]]+\]", c.name)]
    catch_all = [c for c in children if re.fullmatch(r"\[\[?\.\.\.[^\]]+\]\]?", c.name)]
    out += literal + dynamic + catch_all
    for group in (c for c in children if re.fullmatch(r"\(.+\)", c.name)):
        out += _match_segment(group, segment)
    return out


_IMPORT_RX = re.compile(
    r"""(?:import\s[^'"]*?from\s*|import\s*\(|require\s*\()\s*['"](\.[^'"]+)['"]"""
)


def local_imports(path: Path) -> list[Path]:
    """Relative imports of a JS module, resolved to files (one level)."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    found = []
    for spec in _IMPORT_RX.findall(text):
        target = (path.parent / spec).resolve(strict=False)
        candidates = [target] + [target.with_name(target.name + ext) for ext in JS_EXTS]
        candidates += [target / f"index{ext}" for ext in JS_EXTS]
        for c in candidates:
            if c.is_file():
                found.append(c)
                break
    return found


def map_route(sb: RepoSandbox, page_path: str) -> dict:
    """URL path -> candidate source files in a Next.js App Router project.

    Deterministic. Returns the page/route file(s), the layout chain from the
    root, special files (robots/sitemap/not-found/middleware), next.config,
    and the modules those import (data files are a common culprit).
    """
    if not isinstance(page_path, str) or not page_path.startswith("/"):
        raise SandboxError("page_path must start with '/'")
    path_only = page_path.split("?")[0].split("#")[0]
    segments = [s for s in path_only.split("/") if s]
    result: dict[str, list[str]] = {
        "page_files": [],
        "layouts": [],
        "special_files": [],
        "config_files": [],
        "imported_modules": [],
    }
    for app_dir in find_app_dirs(sb):
        project = app_dir.parent if app_dir.parent.name != "src" else app_dir.parent.parent
        # walk the segment tree, tracking every viable directory chain
        chains: list[list[Path]] = [[app_dir]]
        for seg in segments:
            nxt = []
            for chain in chains:
                last = chain[-1]
                if re.fullmatch(r"\[\[?\.\.\..+\]\]?", last.name):
                    nxt.append(chain)  # catch-all keeps consuming segments
                    continue
                for child in _match_segment(last, seg):
                    nxt.append([*chain, child])
            chains = nxt
        for chain in chains:
            leaf = chain[-1]
            for stem in _ROUTE_FILES:
                f = _find_file(leaf, stem)
                if f:
                    result["page_files"].append(sb.rel(f))
            d = leaf
            while True:  # layouts from the leaf up to app/
                lay = _find_file(d, "layout")
                if lay:
                    result["layouts"].append(sb.rel(lay))
                if d == app_dir:
                    break
                d = d.parent
        for stem in _SPECIAL_FILES:
            f = _find_file(app_dir, stem) or _find_file(project, stem)
            if f:
                result["special_files"].append(sb.rel(f))
        for name in ("next.config.js", "next.config.mjs", "next.config.ts"):
            if (project / name).is_file():
                result["config_files"].append(sb.rel(project / name))
    for key in ("page_files", "layouts"):
        for rel in result[key]:
            for imp in local_imports(sb.root / rel):
                if imp.is_relative_to(sb.root):
                    result["imported_modules"].append(sb.rel(imp))
    for key, values in result.items():
        result[key] = list(dict.fromkeys(values))  # de-dupe, keep order
    result["layouts"].reverse()  # root first
    return result


# --------------------------------------------------------------------------- tool specs


def _obj(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required}


TOOL_SPECS: list[ToolSpec] = [
    ToolSpec(
        name="list_changed_files",
        description="Files changed in the pull request, with added/removed line counts.",
        parameters=_obj({}, []),
    ),
    ToolSpec(
        name="get_file_diff",
        description="The unified diff hunk(s) of one changed file.",
        parameters=_obj({"path": {"type": "string"}}, ["path"]),
    ),
    ToolSpec(
        name="read_file",
        description=f"Read lines of a repository file (max {MAX_READ_LINES} lines per call).",
        parameters=_obj(
            {
                "path": {"type": "string"},
                "start": {"type": "integer", "description": "1-based first line"},
                "end": {"type": "integer", "description": "last line (inclusive)"},
            },
            ["path"],
        ),
    ),
    ToolSpec(
        name="grep_repo",
        description=f"Regex search over repository files (max {MAX_GREP_MATCHES} matches).",
        parameters=_obj(
            {
                "pattern": {"type": "string"},
                "glob": {"type": "string", "description": "e.g. **/*.js"},
            },
            ["pattern"],
        ),
    ),
    ToolSpec(
        name="map_route",
        description=(
            "Map a URL path to the Next.js App Router files that render it: page, layouts, "
            "robots/sitemap, next.config and the modules they import."
        ),
        parameters=_obj({"page_path": {"type": "string"}}, ["page_path"]),
    ),
    ToolSpec(
        name="get_snapshot",
        description="A crawled SEO field of a page on the base (production) or head (preview).",
        parameters=_obj(
            {
                "page_path": {"type": "string"},
                "side": {"type": "string", "enum": ["base", "head"]},
                "field": {"type": "string", "enum": list(SNAPSHOT_FIELDS)},
            },
            ["page_path", "side", "field"],
        ),
    ),
]


def call_tool(sb: RepoSandbox, name: str, args: dict) -> str:
    """Dispatch one tool call; always returns a string for the model.
    Sandbox violations and bad arguments come back as an error string."""
    try:
        if name == "list_changed_files":
            out: Any = sb.list_changed_files()
        elif name == "get_file_diff":
            out = sb.get_file_diff(args.get("path", ""))
        elif name == "read_file":
            out = sb.read_file(args.get("path", ""), args.get("start", 1), args.get("end"))
        elif name == "grep_repo":
            out = sb.grep_repo(args.get("pattern", ""), args.get("glob", "**/*"))
        elif name == "map_route":
            out = sb.map_route(args.get("page_path", ""))
        elif name == "get_snapshot":
            out = sb.get_snapshot(
                args.get("page_path", ""), args.get("side", ""), args.get("field", "")
            )
        else:
            return f"error: unknown tool {name!r}"
    except SandboxError as exc:
        return f"error: {exc}"
    except (TypeError, ValueError) as exc:
        return f"error: bad arguments: {exc}"
    return out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
