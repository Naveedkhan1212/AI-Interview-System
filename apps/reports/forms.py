from django import forms
from django.utils.translation import gettext_lazy as _

from .disputes import MAX_REASON, MAX_RESPONSE, MIN_REASON, MIN_RESPONSE


class DisputeForm(forms.Form):
    reason = forms.CharField(
        label=_("Why do you think this score is unfair?"), min_length=MIN_REASON, max_length=MAX_REASON,
        widget=forms.Textarea(attrs={"rows": 4, "class": "form-control"}),
        help_text=_("Be specific: say what your answer already covered or what the score missed."),
    )


class DecisionForm(forms.Form):
    decision = forms.ChoiceField(choices=[("accept", _("Accept: change the score")), ("reject", _("Reject: keep the score"))])
    new_score = forms.FloatField(
        required=False, min_value=0, max_value=10, label=_("New score (0 to 10)"),
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.1", "min": "0", "max": "10"}),
    )
    response = forms.CharField(
        label=_("Explanation for the candidate"), min_length=MIN_RESPONSE, max_length=MAX_RESPONSE,
        widget=forms.Textarea(attrs={"rows": 4, "class": "form-control"}),
    )

    def clean(self):
        data = super().clean()
        if data.get("decision") == "accept" and data.get("new_score") is None and "new_score" not in self.errors:
            self.add_error("new_score", _("Enter the new score when you accept a dispute."))
        return data
