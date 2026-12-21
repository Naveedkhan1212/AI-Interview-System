import os

from django import forms
from django.conf import settings
from django.utils.text import get_valid_filename
from django.utils.translation import gettext_lazy as _

from apps.accounts.forms import BootstrapMixin
from services.cv_parser import CVParseError, extract_pdf_text


class CVUploadForm(BootstrapMixin, forms.Form):
    file = forms.FileField(
        label=_("PDF file"),
        widget=forms.ClearableFileInput(attrs={"accept": ".pdf,application/pdf"}),
    )

    def clean_file(self):
        uploaded = self.cleaned_data["file"]

        if not uploaded.name.lower().endswith(".pdf"):
            raise forms.ValidationError(_("Only PDF files are allowed."))

        max_mb = settings.CV_MAX_UPLOAD_MB
        if uploaded.size > max_mb * 1024 * 1024:
            raise forms.ValidationError(_("The file is too large. The limit is %(mb)s MB.") % {"mb": max_mb})

        data = uploaded.read()
        uploaded.seek(0)  # rewind so Django can save the file afterwards
        try:
            self.result = extract_pdf_text(
                data, max_pages=settings.CV_MAX_PAGES, min_chars=settings.CV_MIN_TEXT_CHARS
            )
        except CVParseError as error:
            raise forms.ValidationError(str(error))

        # Name used only for display (never for storage)
        safe_name = get_valid_filename(os.path.basename(uploaded.name)) or "cv.pdf"
        self.display_name = safe_name[-255:]
        return uploaded
