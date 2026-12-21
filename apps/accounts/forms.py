from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, UserCreationForm
from django.utils.translation import gettext_lazy as _

from .models import CandidateProfile, User


class BootstrapMixin:
    """Adds Bootstrap 5 CSS classes to every field."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                css = "form-check-input"
            elif isinstance(field.widget, forms.Select):
                css = "form-select"
            else:
                css = "form-control"
            field.widget.attrs["class"] = f"{field.widget.attrs.get('class', '')} {css}".strip()


class LoginForm(BootstrapMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = _("Username or email")


class CandidateRegistrationForm(BootstrapMixin, UserCreationForm):
    """Public sign-up. The role is NEVER taken from the form, so nobody can make themselves an admin."""

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("first_name", "last_name", "username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(_("An account with this email already exists."))
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.CANDIDATE
        if commit:
            user.save()
        return user


class UserNameForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name")


class CandidateProfileForm(BootstrapMixin, forms.ModelForm):
    # Links typed without "http://" are treated as https
    linkedin_url = forms.URLField(label=_("LinkedIn URL"), required=False, assume_scheme="https")

    class Meta:
        model = CandidateProfile
        fields = (
            "phone", "country", "headline", "education",
            "experience_years", "linkedin_url", "preferred_language", "bio",
        )
        widgets = {"bio": forms.Textarea(attrs={"rows": 4})}


class StyledPasswordChangeForm(BootstrapMixin, PasswordChangeForm):
    pass
