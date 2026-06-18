#!/usr/bin/env python3
"""
One-shot build: download texts then compile EPUBs for all (or selected) volumes.

Usage:
    python scripts/build_all.py              # full build
    python scripts/build_all.py 1 7 24       # only those volumes
    python scripts/build_all.py --force      # rebuild existing EPUBs too
"""

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import download
import build_epub


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logger = logging.getLogger(__name__)

    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    vols: list[int] | None = [int(a) for a in args if a.isdigit()] or None

    logger.info("=" * 60)
    logger.info("Harvard Classics EPUB Builder")
    logger.info("=" * 60)

    logger.info("\nPhase 1 — Downloading source texts from Project Gutenberg")
    download.main(vols)

    logger.info("\nPhase 2 — Building EPUB files")
    build_epub.main(vols)

    logger.info("\nDone. EPUBs are in output/epubs/")


if __name__ == "__main__":
    main()
