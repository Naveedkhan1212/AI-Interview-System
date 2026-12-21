from django import forms
from django.utils.translation import gettext_lazy as _

from apps.accounts.forms import BootstrapMixin

from .models import Job
from .skills import MAX_SKILL_LENGTH, MAX_SKILLS, parse_skills


class JobForm(BootstrapMixin, forms.ModelForm):
    required_skills_text = forms.CharField(
        label=_("Required skills"),
        help_text=_("Separate skills with commas, for example: Python, SQL, Machine Learning"),
        widget=forms.Textarea(attrs={"rows": 2}),
    )

    class Meta:
        model = Job
        fields = (
            "title", "description", "required_skills_text", "education_requirement",
            "min_experience_years", "difficulty", "is_active",
        )
        widgets = {"description": forms.Textarea(attrs={"rows": 6})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["required_skills_text"].initial = ", ".join(self.instance.required_skills)

    def clean_required_skills_text(self):
        skills = parse_skills(self.cleaned_data["required_skills_text"])
        if not skills:
            raise forms.ValidationError(_("Enter at least one required skill."))
        if len(skills) > MAX_SKILLS:
            raise forms.ValidationError(_("Please enter at most %(n)d skills.") % {"n": MAX_SKILLS})
        if any(len(s) > MAX_SKILL_LENGTH for s in skills):
            raise forms.ValidationError(_("Each skill must be at most %(n)d characters.") % {"n": MAX_SKILL_LENGTH})
        return skills

    def save(self, commit=True):
        job = super().save(commit=False)
        job.required_skills = self.cleaned_data["required_skills_text"]
        if commit:
            job.save()
        return job
