# Harvard Classics — Public Domain EPUB Library

Builds one EPUB per volume for all 50 volumes of the **Harvard Classics**
(also called "Dr. Eliot's Five-Foot Shelf"), edited by Charles W. Eliot and
published by P.F. Collier & Son in 1909. All works are in the public domain.

Source texts are downloaded from [Project Gutenberg](https://www.gutenberg.org).

## Quick start

```bash
pip install -r requirements.txt
python scripts/build_all.py        # download + build all 50 volumes
```

EPUBs are written to `output/epubs/`.

## Individual steps

```bash
# Download only
python scripts/download.py               # all volumes
python scripts/download.py 1 5 24        # specific volumes

# Build EPUBs only (texts must already be downloaded)
python scripts/build_epub.py             # all volumes
python scripts/build_epub.py 1 5 24      # specific volumes
python scripts/build_epub.py --force     # rebuild existing EPUBs

# Full pipeline for specific volumes
python scripts/build_all.py 1 7 24
```

## Catalog verification

Some Project Gutenberg IDs are flagged `needs_verification: true` in the
catalog. Run:

```bash
python scripts/download.py --verify
```

to list them. Visit <https://www.gutenberg.org> and search by title/author to
confirm or correct the ID in `catalog/harvard_classics.json`, then re-run the
download step.

## Output naming

```
output/epubs/harvard_classics_vol01.epub   ← Vol 1: Franklin, Woolman, Penn
output/epubs/harvard_classics_vol02.epub   ← Vol 2: Plato, Epictetus, Aurelius
...
output/epubs/harvard_classics_vol50.epub   ← Vol 50: Reader's Guide
```

## Project structure

```
catalog/
  harvard_classics.json    — machine-readable volume/work metadata
scripts/
  download.py              — fetch plain-text files from Project Gutenberg
  build_epub.py            — compile downloaded texts into EPUB files
  build_all.py             — run both steps in sequence
output/                    — generated files (git-ignored)
  texts/                   — downloaded .txt source files
  epubs/                   — finished .epub files
```

## Notes

- Downloaded texts and generated EPUBs are **not** committed to the repository
  (see `.gitignore`). Run the build scripts to regenerate them.
- A handful of volumes (especially essay anthologies and the Reader's Guide)
  do not have a single matching Gutenberg entry. Their `gutenberg_id` is `null`
  in the catalog; the epub will contain a placeholder page with instructions.
- Volumes 40–42 (English Poetry I–III) and 43 (American Historical Documents)
  are anthology-style; individual poems/documents may require sourcing from
  multiple Gutenberg IDs.
