#!/usr/bin/env python3
"""
Build one EPUB per Harvard Classics volume from the downloaded plain-text files.

Usage:
    python scripts/build_epub.py             # build all 50 volumes
    python scripts/build_epub.py 1 5 10      # build only volumes 1, 5, 10
    python scripts/build_epub.py --force     # rebuild even if EPUB already exists
"""

import json
import logging
import re
import sys
from pathlib import Path
from typing import Optional

from ebooklib import epub

REPO_ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = REPO_ROOT / "catalog" / "harvard_classics.json"
TEXTS_DIR = REPO_ROOT / "output" / "texts"
EPUBS_DIR = REPO_ROOT / "output" / "epubs"

FORCE_REBUILD = "--force" in sys.argv

logger = logging.getLogger(__name__)

# ── CSS injected into every EPUB ─────────────────────────────────────────────

STYLESHEET = """\
body {
    font-family: Georgia, "Times New Roman", serif;
    margin: 4% 6%;
    line-height: 1.65;
    color: #1a1a1a;
}
h1 { font-size: 1.9em; margin: 0 0 0.4em; }
h2 { font-size: 1.4em; margin: 1.6em 0 0.3em; }
h3 { font-size: 1.15em; margin: 1.2em 0 0.2em; }
p {
    margin: 0.4em 0;
    text-indent: 1.5em;
}
p.noindent, h1 + p, h2 + p, h3 + p, .noindent { text-indent: 0; }
.title-page {
    text-align: center;
    margin-top: 15%;
}
.title-page h1 { font-size: 2.2em; }
.title-page .subtitle { font-size: 1.1em; font-style: italic; margin: 0.5em 0; }
.title-page .byline { margin-top: 1.5em; font-size: 1em; }
.work-header {
    text-align: center;
    border-top: 2px solid #888;
    padding-top: 2em;
    margin-top: 2em;
}
.work-header h2 { font-size: 1.6em; }
.unavailable {
    color: #666;
    font-style: italic;
    border: 1px dashed #aaa;
    padding: 1em;
    margin: 2em 0;
}
"""

# ── Gutenberg boilerplate stripping ──────────────────────────────────────────

_PG_START_RE = re.compile(
    r"\*{3}\s*START OF (THE|THIS) PROJECT GUTENBERG",
    re.IGNORECASE,
)
_PG_END_RE = re.compile(
    r"\*{3}\s*END OF (THE|THIS) PROJECT GUTENBERG",
    re.IGNORECASE,
)


def strip_gutenberg_boilerplate(raw: str) -> str:
    lines = raw.splitlines()
    start = 0
    end = len(lines)

    for i, line in enumerate(lines):
        if _PG_START_RE.search(line):
            start = i + 1
            break

    for i in range(len(lines) - 1, start, -1):
        if _PG_END_RE.search(lines[i]):
            end = i
            break

    return "\n".join(lines[start:end]).strip()


# ── Chapter detection ─────────────────────────────────────────────────────────

_CHAPTER_RE = re.compile(
    r"^(CHAPTER|Chapter|BOOK|Book|PART|Part|SECTION|Section"
    r"|CANTO|Canto|ACT|Act|SCENE|Scene|LETTER|Letter|ODE|Ode)\b"
    r"[\s\.\-—IVXLCDM\d]*$",
)

_SHORT_HEADING_RE = re.compile(r"^[A-Z][^a-z]{0,80}$")


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def text_to_chapters(text: str, fallback_title: str) -> list[tuple[str, str]]:
    """
    Split plain text into (chapter_title, xhtml_body) tuples.
    Falls back to a single chapter if no headings are found.
    """
    paragraphs = re.split(r"\n{2,}", text)

    chapters: list[tuple[str, list[str]]] = []
    cur_title = fallback_title
    cur_paras: list[str] = []

    for raw in paragraphs:
        para = raw.strip()
        if not para:
            continue

        is_heading = (
            len(para) < 120
            and "\n" not in para
            and (_CHAPTER_RE.match(para) or _SHORT_HEADING_RE.match(para))
        )

        if is_heading and cur_paras:
            chapters.append((cur_title, cur_paras))
            cur_title = para
            cur_paras = []
        elif is_heading:
            cur_title = para
        else:
            cur_paras.append(para)

    if cur_paras:
        chapters.append((cur_title, cur_paras))

    if not chapters:
        return [(fallback_title, "<p><em>(no content)</em></p>")]

    result = []
    for title, paras in chapters:
        lines_html = []
        for p in paras:
            p_escaped = _escape(p).replace("\n", "<br/>")
            lines_html.append(f"<p>{p_escaped}</p>")
        result.append((title, "\n".join(lines_html)))

    return result


# ── XHTML wrapper ─────────────────────────────────────────────────────────────

def xhtml_page(title: str, body: str) -> str:
    """
    Build an HTML string suitable for ebooklib's EpubHtml.content.
    ebooklib parses this with lxml.html, which rejects strings containing
    an XML encoding declaration, so we omit it and let ebooklib add its own
    XHTML wrapper from its internal template.
    """
    safe_title = _escape(title)
    return (
        f"<html><head><title>{safe_title}</title></head>"
        f"<body>\n{body}\n</body></html>"
    )


# ── EPUB construction ─────────────────────────────────────────────────────────

def load_work_text(gutenberg_id: int, vol_num: int) -> Optional[str]:
    path = TEXTS_DIR / f"vol{vol_num:02d}" / f"pg{gutenberg_id}.txt"
    if not path.exists():
        return None
    try:
        try:
            raw = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raw = path.read_text(encoding="latin-1")
        return strip_gutenberg_boilerplate(raw) or None
    except OSError as exc:
        logger.warning("    Could not read %s: %s", path, exc)
        return None


def build_volume_epub(vol: dict) -> Optional[Path]:
    vol_num = vol["volume"]
    vol_title = vol["title"]
    full_title = vol.get("full_title", vol_title)
    epub_path = EPUBS_DIR / f"harvard_classics_vol{vol_num:02d}.epub"

    if epub_path.exists() and not FORCE_REBUILD:
        logger.info("  EXISTS %s", epub_path.name)
        return epub_path

    EPUBS_DIR.mkdir(parents=True, exist_ok=True)

    book = epub.EpubBook()
    book.set_identifier(f"harvard-classics-vol{vol_num:02d}")
    book.set_title(f"Harvard Classics, Vol. {vol_num}: {vol_title}")
    book.add_author("Charles W. Eliot", role="edt", uid="editor")
    book.set_language("en")
    book.add_metadata("DC", "publisher", "P.F. Collier &amp; Son")
    book.add_metadata("DC", "date", "1909")
    book.add_metadata("DC", "description", full_title)
    book.add_metadata("DC", "rights", "Public Domain")
    book.add_metadata("DC", "source", "Project Gutenberg (gutenberg.org)")

    for work in vol.get("works", []):
        if work.get("author"):
            book.add_author(work["author"], role="aut")

    css_item = epub.EpubItem(
        uid="main_css",
        file_name="style/main.css",
        media_type="text/css",
        content=STYLESHEET,
    )
    book.add_item(css_item)

    # ── title page ────────────────────────────────────────────────────────────
    title_body = (
        '<div class="title-page">\n'
        f"<h1>Harvard Classics</h1>\n"
        f"<h2>Volume {vol_num}</h2>\n"
        f'<p class="subtitle">{_escape(vol_title)}</p>\n'
        f'<p class="subtitle">{_escape(full_title)}</p>\n'
        '<p class="byline">Edited by Charles W. Eliot, LL.D.</p>\n'
        "<p>P.F. Collier &amp; Son, New York, 1909</p>\n"
        "<p><em>Public Domain</em></p>\n"
        "</div>"
    )
    title_ch = epub.EpubHtml(title="Title Page", file_name="title_page.xhtml", lang="en")
    title_ch.content = xhtml_page(vol_title, title_body)
    title_ch.add_item(css_item)
    book.add_item(title_ch)

    spine: list = [title_ch]
    toc_entries: list = [title_ch]

    # ── works ─────────────────────────────────────────────────────────────────
    for w_idx, work in enumerate(vol.get("works", []), start=1):
        work_title = work["title"]
        author = work.get("author", "Anonymous")
        gid = work.get("gutenberg_id")

        logger.info("    Work %d/%d: %s", w_idx, len(vol["works"]), work_title)

        # work header page
        w_header_body = (
            '<div class="work-header">\n'
            f"<h2>{_escape(work_title)}</h2>\n"
            f"<p>by {_escape(author)}</p>\n"
            "</div>"
        )
        w_header = epub.EpubHtml(
            title=work_title,
            file_name=f"w{w_idx:02d}_header.xhtml",
            lang="en",
        )
        w_header.content = xhtml_page(work_title, w_header_body)
        w_header.add_item(css_item)
        book.add_item(w_header)
        spine.append(w_header)
        toc_entries.append(w_header)

        # load text
        text = load_work_text(gid, vol_num) if gid else None

        if text:
            chapters = text_to_chapters(text, work_title)
            logger.info("      → %d chapter(s)", len(chapters))
            ch_items = []
            for c_idx, (ch_title, ch_body) in enumerate(chapters, start=1):
                ch = epub.EpubHtml(
                    title=ch_title,
                    file_name=f"w{w_idx:02d}_c{c_idx:03d}.xhtml",
                    lang="en",
                )
                ch.content = xhtml_page(ch_title, f"<h3>{_escape(ch_title)}</h3>{ch_body}")
                ch.add_item(css_item)
                book.add_item(ch)
                spine.append(ch)
                ch_items.append(ch)
            toc_entries.append((epub.Section(work_title), ch_items))
        else:
            note = work.get("note", "")
            search_tip = (
                f"Search <a href='https://www.gutenberg.org'>gutenberg.org</a> "
                f"for: <em>{_escape(work_title)}</em>."
            )
            if note:
                search_tip += f" Note: {_escape(note)}"
            unavail_body = (
                f'<div class="unavailable">\n'
                f"<p><strong>Text not downloaded.</strong></p>\n"
                f"<p>Gutenberg ID: {gid or 'not assigned'}</p>\n"
                f"<p>{search_tip}</p>\n"
                f"<p>Re-run <code>python scripts/download.py {vol_num}</code> "
                f"and then <code>python scripts/build_epub.py {vol_num} --force</code>.</p>\n"
                "</div>"
            )
            placeholder = epub.EpubHtml(
                title=f"{work_title} [unavailable]",
                file_name=f"w{w_idx:02d}_unavail.xhtml",
                lang="en",
            )
            placeholder.content = xhtml_page(work_title, unavail_body)
            placeholder.add_item(css_item)
            book.add_item(placeholder)
            spine.append(placeholder)

    # ── navigation ────────────────────────────────────────────────────────────
    book.toc = tuple(toc_entries)
    book.add_item(epub.EpubNcx())
    nav = epub.EpubNav()
    book.add_item(nav)
    book.spine = ["nav"] + spine

    try:
        epub.write_epub(str(epub_path), book, {"epub3_pages": False})
        logger.info("  BUILT %s", epub_path.name)
        return epub_path
    except Exception as exc:
        logger.error("  ERROR building %s: %s", epub_path.name, exc)
        return None


# ── entry point ───────────────────────────────────────────────────────────────

def main(target_volumes: Optional[list[int]] = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    target_volumes = target_volumes or list(range(1, 51))
    volumes = [v for v in catalog["volumes"] if v["volume"] in target_volumes]

    built = failed = 0
    for vol in volumes:
        logger.info("\nVol %02d: %s", vol["volume"], vol["title"])
        result = build_volume_epub(vol)
        if result:
            built += 1
        else:
            failed += 1

    logger.info("\n%s", "=" * 60)
    logger.info("EPUBs built  : %d", built)
    logger.info("Failures     : %d", failed)
    logger.info("Output dir   : %s", EPUBS_DIR)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    vols = [int(a) for a in args if a.isdigit()] or None
    main(vols)
