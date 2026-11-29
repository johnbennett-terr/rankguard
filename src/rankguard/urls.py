"""URL <-> path normalization.

`to_path` is the single place that decides whether a URL refers to "this
site" (in which case rules compare it as a path) or somewhere external (in
which case it's out of scope). Base host, head host, and the production
domain are all treated as "this site" so that a canonical tag pointing at
the production domain compares equal to the same page fetched from a
preview deployment.
"""

from __future__ import annotations

from urllib.parse import urlsplit


def to_path(url: str | None, known_hosts: set[str]) -> str | None:
    """Normalize `url` to a site-relative path, or None if it's external.

    - Absolute URLs are only kept if their host is in `known_hosts`
      (case-insensitive).
    - Scheme-relative ("//host/path") URLs are treated the same as absolute.
    - Relative URLs (no host at all) are assumed internal.
    - Trailing slashes are dropped except on the root path.
    - Fragments are always dropped; query strings are kept if present.
    """
    if not url:
        return None

    parts = urlsplit(url)

    if parts.netloc:
        host = parts.netloc.lower()
        allowed = {h.lower() for h in known_hosts}
        if host not in allowed:
            return None

    path = parts.path or "/"
    if not path.startswith("/"):
        path = "/" + path
    if len(path) > 1:
        path = path.rstrip("/") or "/"

    if parts.query:
        path = f"{path}?{parts.query}"

    return path
