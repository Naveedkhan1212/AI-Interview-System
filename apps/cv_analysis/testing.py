"""Shared helpers for tests that need real CV files (kept out of production code paths)."""
import os
import shutil
import tempfile

from django.core.files.base import ContentFile
from django.test import override_settings

from services.cv_parser import extract_pdf_text
from services.test_helpers import SAMPLE_LINES, make_pdf

from .analysis import analyze_cv
from .models import CV

RICH_LINES = [
    "Naveed Khan",
    "Summary",
    "AI student building ML systems.",
    "Skills: Python, SQL, Docker",
    "Experience",
    "ML Engineer 2023 - 2025",
    "Built pipelines with Python, pandas and scikit-learn.",
    "Education",
    "BS Artificial Intelligence, IMSciences, 2024 - 2028",
]


class PrivateFilesMixin:
    """Each test uses its own empty private folder, so tests never touch real CV files."""

    def setUp(self):
        super().setUp()
        self.private_dir = tempfile.mkdtemp()
        override = override_settings(PRIVATE_MEDIA_ROOT=self.private_dir)
        override.enable()
        self.addCleanup(override.disable)
        self.addCleanup(shutil.rmtree, self.private_dir, ignore_errors=True)

    def stored_files(self):
        folder = os.path.join(self.private_dir, "cvs")
        return os.listdir(folder) if os.path.isdir(folder) else []


def create_cv(user, lines=None, analyze=True):
    data = make_pdf(lines or SAMPLE_LINES)
    result = extract_pdf_text(data, min_chars=10)
    cv = CV(candidate=user, original_filename="cv.pdf", file_size=len(data),
            page_count=result.page_count, extracted_text=result.text)
    cv.file.save("cv.pdf", ContentFile(data), save=False)
    cv.save()
    if analyze:
        analyze_cv(cv)
    return cv
