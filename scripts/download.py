#!/usr/bin/env python3
"""
Download plain-text source files for all 50 Harvard Classics volumes.

Sources tried in order:
  1. GITenberg (GitHub mirror of Project Gutenberg) — accessible from most
     cloud environments where gutenberg.org is blocked.
  2. Project Gutenberg direct URLs — works when gutenberg.org is reachable.

Usage:
    python scripts/download.py             # download all volumes
    python scripts/download.py 1 5 10      # download only those volumes
    python scripts/download.py --verify    # list works with uncertain PG IDs
    python scripts/download.py --resolve   # look up missing GITenberg repo names
"""

import json
import logging
import sys
import time
from pathlib import Path
from typing import Optional

import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = REPO_ROOT / "catalog" / "harvard_classics.json"
TEXTS_DIR = REPO_ROOT / "output" / "texts"
GITENBERG_CACHE = REPO_ROOT / "catalog" / "gitenberg_repos.json"

HEADERS = {
    "User-Agent": "Harvard-Classics-EPUB-Builder/1.0 (educational; github.com)"
}

# Project Gutenberg direct URL patterns (blocked in some cloud envs)
PG_DIRECT_PATTERNS = [
    "https://www.gutenberg.org/files/{id}/{id}-0.txt",
    "https://www.gutenberg.org/files/{id}/{id}.txt",
    "https://www.gutenberg.org/ebooks/{id}.txt.utf-8",
    "https://www.gutenberg.org/cache/epub/{id}/pg{id}.txt",
]

logger = logging.getLogger(__name__)


# ── GITenberg repo resolution ─────────────────────────────────────────────────

def load_gitenberg_cache() -> dict[str, str]:
    """Load cached {gutenberg_id: repo_name} mappings."""
    if GITENBERG_CACHE.exists():
        return json.loads(GITENBERG_CACHE.read_text(encoding="utf-8"))
    return {}


def save_gitenberg_cache(cache: dict[str, str]) -> None:
    GITENBERG_CACHE.parent.mkdir(parents=True, exist_ok=True)
    GITENBERG_CACHE.write_text(
        json.dumps(cache, indent=2, sort_keys=True), encoding="utf-8"
    )


def lookup_gitenberg_repo(gutenberg_id: int) -> Optional[str]:
    """
    Query the GitHub search API to find the GITenberg repo name for a PG ID.
    Returns the repo name (e.g. 'The-Voyage-of-the-Beagle_944') or None.
    Respects GitHub's unauthenticated rate limit (10 req/min) with delays.
    """
    url = (
        f"https://api.github.com/search/repositories"
        f"?q=org:GITenberg+{gutenberg_id}&per_page=10"
    )
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code == 403:
            logger.warning("    GitHub API rate-limited; slow down or add a token")
            return None
        if resp.status_code != 200:
            return None
        items = resp.json().get("items", [])
        for item in items:
            name = item["name"]
            # repo name must end with _{id} or __{id}
            if name.endswith(f"_{gutenberg_id}") or name.endswith(f"__{gutenberg_id}"):
                return name
    except requests.RequestException as exc:
        logger.debug("    GitHub search error: %s", exc)
    return None


def gitenberg_url(repo_name: str, gutenberg_id: int) -> list[str]:
    """Return candidate raw GitHub URLs for a GITenberg repo."""
    base = f"https://raw.githubusercontent.com/GITenberg/{repo_name}/master"
    return [
        f"{base}/{gutenberg_id}.txt",
        f"{base}/{gutenberg_id}-0.txt",
        f"{base}/{gutenberg_id}-8.txt",
    ]


# ── Download logic ────────────────────────────────────────────────────────────

def _try_urls(urls: list[str], dest: Path) -> bool:
    """Try each URL in order; write to dest on first success. Return True/False."""
    for url in urls:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=30)
            if resp.status_code == 200 and len(resp.content) > 2000:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(resp.content)
                logger.info("    OK    %s  (%s bytes)", dest.name, f"{len(resp.content):,}")
                logger.debug("          <- %s", url)
                return True
        except requests.RequestException as exc:
            logger.debug("    skip  %s: %s", url, exc)
        time.sleep(0.2)
    return False


def download_work(
    work: dict,
    vol_num: int,
    gitenberg_cache: dict[str, str],
) -> str:
    """
    Download one work. Returns 'ok', 'exists', 'failed', or 'no_id'.
    Updates gitenberg_cache in place when a new repo is resolved.
    """
    gid = work.get("gutenberg_id")
    title = work["title"]

    if not gid:
        logger.warning("    SKIP  '%s' — no Gutenberg ID", title)
        return "no_id"

    dest = TEXTS_DIR / f"vol{vol_num:02d}" / f"pg{gid}.txt"
    if dest.exists():
        logger.info("    EXIST pg%s.txt  ('%s')", gid, title[:60])
        return "exists"

    logger.info("    DL    pg%s  '%s'", gid, title[:60])

    # Build URL candidates
    candidate_urls: list[str] = []

    # 1. GITenberg via cached or catalog-supplied repo name
    repo = work.get("gitenberg_repo") or gitenberg_cache.get(str(gid))
    if repo:
        candidate_urls += gitenberg_url(repo, gid)

    # 2. Project Gutenberg direct
    candidate_urls += [p.format(id=gid) for p in PG_DIRECT_PATTERNS]

    if _try_urls(candidate_urls, dest):
        return "ok"

    # 3. Try to resolve GITenberg repo via GitHub search API (rate-limited)
    logger.info("    lookup GITenberg repo for PG %s …", gid)
    time.sleep(6)  # stay under 10 req/min unauthenticated limit
    repo = lookup_gitenberg_repo(gid)
    if repo:
        gitenberg_cache[str(gid)] = repo
        save_gitenberg_cache(gitenberg_cache)
        logger.info("    found  repo: %s", repo)
        if _try_urls(gitenberg_url(repo, gid), dest):
            return "ok"

    logger.warning("    FAIL  pg%s  '%s'", gid, title[:60])
    return "failed"


def download_volume(vol: dict, gitenberg_cache: dict[str, str]) -> dict:
    vol_num = vol["volume"]
    vol_dir = TEXTS_DIR / f"vol{vol_num:02d}"
    vol_dir.mkdir(parents=True, exist_ok=True)

    summary: dict = {"volume": vol_num, "works": []}
    for work in vol.get("works", []):
        status = download_work(work, vol_num, gitenberg_cache)
        summary["works"].append({"title": work["title"], "status": status})
        if status not in ("exists", "no_id"):
            time.sleep(1.0)  # polite delay between network requests

    return summary


# ── Utilities ─────────────────────────────────────────────────────────────────

def show_verification_report(catalog: dict) -> None:
    print("\nWorks flagged needs_verification=true:")
    print("-" * 70)
    for vol in catalog["volumes"]:
        for work in vol.get("works", []):
            if work.get("needs_verification"):
                gid = work.get("gutenberg_id", "null")
                note = work.get("note", "")
                print(f"  Vol {vol['volume']:2d}  PG {str(gid):>6}  {work['title']}")
                if note:
                    print(f"               {note}")
    print()


def resolve_gitenberg_repos(catalog: dict, limit: int = 20) -> None:
    """
    Look up and cache GITenberg repo names for works that lack one.
    Capped at `limit` API calls to avoid hitting rate limits.
    """
    cache = load_gitenberg_cache()
    found = 0

    for vol in catalog["volumes"]:
        for work in vol.get("works", []):
            gid = work.get("gutenberg_id")
            if not gid:
                continue
            if str(gid) in cache or work.get("gitenberg_repo"):
                continue
            if found >= limit:
                print(f"\nReached limit of {limit} lookups. Re-run to continue.")
                return
            print(f"  Resolving PG {gid}: {work['title'][:60]} …", end=" ", flush=True)
            time.sleep(6)
            repo = lookup_gitenberg_repo(gid)
            if repo:
                cache[str(gid)] = repo
                save_gitenberg_cache(cache)
                print(repo)
            else:
                print("not found")
            found += 1

    print(f"\nDone. {found} new repos resolved. Cache: {GITENBERG_CACHE}")


# ── Entry point ───────────────────────────────────────────────────────────────

def main(target_volumes: Optional[list[int]] = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    gitenberg_cache = load_gitenberg_cache()

    if "--verify" in sys.argv:
        show_verification_report(catalog)
        return

    if "--resolve" in sys.argv:
        resolve_gitenberg_repos(catalog)
        return

    target_volumes = target_volumes or list(range(1, 51))
    volumes = [v for v in catalog["volumes"] if v["volume"] in target_volumes]

    if not volumes:
        logger.error("No matching volumes found for: %s", target_volumes)
        sys.exit(1)

    all_summaries = []
    for vol in volumes:
        logger.info("\nVol %02d: %s", vol["volume"], vol["title"])
        summary = download_volume(vol, gitenberg_cache)
        all_summaries.append(summary)

    # Summary
    counts: dict[str, int] = {}
    for s in all_summaries:
        for w in s["works"]:
            k = w["status"]
            counts[k] = counts.get(k, 0) + 1

    total = sum(counts.values())
    logger.info("\n%s", "=" * 60)
    logger.info("Download summary  (total works: %d)", total)
    logger.info("  Downloaded now : %d", counts.get("ok", 0))
    logger.info("  Already on disk: %d", counts.get("exists", 0))
    logger.info("  Failed         : %d", counts.get("failed", 0))
    logger.info("  No ID assigned : %d", counts.get("no_id", 0))
    logger.info("Texts in        : %s", TEXTS_DIR)

    if counts.get("failed", 0):
        logger.warning(
            "\nHint: run  python scripts/download.py --resolve  to auto-look up "
            "GITenberg repo names for failed works (uses GitHub search API, "
            "~6 s/book to stay under unauthenticated rate limit)."
        )


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    vols = [int(a) for a in args if a.isdigit()] or None
    main(vols)
