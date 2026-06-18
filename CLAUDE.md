# CLAUDE.md — Harvard Classics EPUB Library

## What this project does

Builds 50 EPUB files — one per volume — for the Harvard Classics (1909),
sourced from Project Gutenberg plain-text files.

## Key files

| File | Purpose |
|------|---------|
| `catalog/harvard_classics.json` | Ground truth: all 50 volumes, constituent works, and Gutenberg IDs |
| `scripts/download.py` | Downloads `.txt` files from Project Gutenberg into `output/texts/` |
| `scripts/build_epub.py` | Converts downloaded texts into `.epub` files in `output/epubs/` |
| `scripts/build_all.py` | Runs download then build in one command |
| `requirements.txt` | Python dependencies: requests, ebooklib, beautifulsoup4, lxml |

## Running the build

```bash
pip install -r requirements.txt
python scripts/build_all.py        # all 50 volumes
python scripts/build_all.py 1 24   # specific volumes only
```

## Catalog schema

Each entry in `catalog/harvard_classics.json` → `volumes[]` has:

```jsonc
{
  "volume": 1,                          // 1–50
  "title": "Franklin, Woolman, Penn",   // short title
  "full_title": "...",                  // descriptive subtitle
  "works": [
    {
      "title": "...",
      "author": "...",
      "gutenberg_id": 148,              // null if unknown
      "needs_verification": true,       // present when ID is uncertain
      "note": "..."                     // optional human-readable hint
    }
  ]
}
```

## Important conventions

- **One EPUB per Harvard Classics volume**, not per individual work. Volumes
  containing multiple works (e.g. Vol 8: Nine Greek Dramas) combine them into
  a single EPUB with a chapter per work.
- **Output is git-ignored.** `output/texts/` and `output/epubs/` are never
  committed; regenerate by running the scripts.
- **Uncertain Gutenberg IDs** are flagged `needs_verification: true`. Run
  `python scripts/download.py --verify` to list them, then confirm at
  <https://www.gutenberg.org> and update the catalog.
- **Null IDs** mean no Gutenberg entry has been found. The EPUB will contain
  a placeholder page; the ID must be found manually before the text can be
  included.

## Common tasks

### Add or correct a Gutenberg ID
Edit `catalog/harvard_classics.json`, update the `gutenberg_id` field, and
remove `needs_verification` if the ID is now confirmed. Then re-run:
```bash
python scripts/download.py <volume_number>
python scripts/build_epub.py <volume_number> --force
```

### Rebuild a single volume after editing catalog
```bash
python scripts/build_all.py 34 --force
```

### Check download health
```bash
python scripts/download.py --verify   # lists unverified IDs
ls output/texts/vol*/                 # inspect downloaded files
```

## Dependencies

Python 3.11+. Install with:
```bash
pip install -r requirements.txt
```

- `requests` — HTTP downloads from Project Gutenberg
- `ebooklib` — EPUB 3 creation
- `beautifulsoup4` + `lxml` — HTML/XML parsing (used by ebooklib internally)
