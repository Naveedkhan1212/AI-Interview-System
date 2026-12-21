"""
Reads text out of a PDF CV using PyMuPDF.

This file knows nothing about Django, so it can be tested on its own.
It also acts as the safety gate: only real, readable, text-based PDFs get through.
"""
import re
from dataclasses import dataclass

from django.utils.translation import gettext_lazy as _

try:  # new PyMuPDF versions are imported as "pymupdf", older ones as "fitz"
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf

MAX_TEXT_CHARS = 60_000  # keeps the database row and later AI prompts a sensible size


class CVParseError(Exception):
    """Raised with a message that is safe to show to the candidate."""


@dataclass
class ExtractionResult:
    text: str
    page_count: int


def clean_text(raw):
    """Removes null bytes and tidies spaces and blank lines."""
    text = raw.replace("\x00", "")
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pdf_text(data, max_pages=15, min_chars=100):
    """
    Returns ExtractionResult(text, page_count) or raises CVParseError.

    Checks, in order: real PDF header -> opens correctly -> not password protected
    -> not too many pages -> contains enough selectable text (not a scanned image).
    """
    if not data.startswith(b"%PDF-"):
        raise CVParseError(_("This file is not a valid PDF."))

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        raise CVParseError(_("This PDF could not be opened. It may be damaged."))

    with doc:
        if doc.needs_pass:
            raise CVParseError(_("This PDF is password protected. Please upload an unlocked copy."))
        if doc.page_count > max_pages:
            raise CVParseError(_("This PDF has %(n)d pages. A CV can have at most %(max)d pages.") % {"n": doc.page_count, "max": max_pages})
        try:
            pages = [page.get_text("text", sort=True) for page in doc]
        except Exception:
            raise CVParseError(_("The text of this PDF could not be read."))
        page_count = doc.page_count

    text = clean_text("\n".join(pages))
    if len(re.sub(r"\s", "", text)) < min_chars:
        raise CVParseError(_(
            "No readable text was found in this PDF. It may be a scanned image. "
            "Please upload a PDF that was exported from Word or Google Docs."
        ))
    return ExtractionResult(text=text[:MAX_TEXT_CHARS], page_count=page_count)
