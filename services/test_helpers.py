"""Builds small PDF files for tests (used by the cv_parser and cv_analysis tests)."""
try:
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf

SAMPLE_LINES = [
    "Naveed Khan",
    "BS Artificial Intelligence student at IMSciences",
    "Skills: Python, Pandas, SQL, Machine Learning",
    "Experience: built a Django web application with MySQL and Ollama.",
    "Education: Institute of Management Sciences, Peshawar, 2024-2028",
]


def make_pdf(lines=None, pages=1, **save_options):
    """lines=None -> pages with no text at all (like a scanned image)."""
    doc = pymupdf.open()
    for _ in range(pages):
        page = doc.new_page()
        y = 72
        for line in lines or []:
            page.insert_text((72, y), line)
            y += 14
    data = doc.tobytes(**save_options)
    doc.close()
    return data


def make_encrypted_pdf():
    return make_pdf(SAMPLE_LINES, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="owner")
