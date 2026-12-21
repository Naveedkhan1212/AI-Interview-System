"""Small helper functions that prepare numbers for the dashboards (easy to test)."""
from collections import Counter
from datetime import date, datetime, timezone as dt_timezone

from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext as _

from .models import CandidateProfile, User

# Profile fields that count towards "profile completeness"
PROFILE_FIELDS = ("phone", "country", "headline", "education", "linkedin_url", "bio")


def profile_completeness(profile):
    """Returns {'percent': 0-100, 'missing': [labels of empty fields]}."""
    missing = []
    for name in PROFILE_FIELDS:
        if not getattr(profile, name):
            label = str(CandidateProfile._meta.get_field(name).verbose_name)
            missing.append(label[:1].upper() + label[1:])
    filled = len(PROFILE_FIELDS) - len(missing)
    return {"percent": round(filled * 100 / len(PROFILE_FIELDS)), "missing": missing}


def registrations_by_month(months=6):
    """Counts new candidates per month for the last `months` months (including this one)."""
    now = timezone.now()
    index = now.year * 12 + now.month - 1
    buckets = []
    for back in range(months - 1, -1, -1):
        year, month0 = divmod(index - back, 12)
        buckets.append((year, month0 + 1))

    start = datetime(buckets[0][0], buckets[0][1], 1, tzinfo=dt_timezone.utc)
    joined = User.objects.filter(role=User.Role.CANDIDATE, date_joined__gte=start).values_list("date_joined", flat=True)
    counts = Counter((d.year, d.month) for d in joined)

    return {
        "type": "bar",
        "label": _("New candidates"),
        "labels": [date_format(date(y, m, 1), "M Y") for y, m in buckets],
        "values": [counts.get((y, m), 0) for y, m in buckets],
    }


def score_trend(user, limit=12):
    """The candidate's scored interviews over time (oldest first), for the dashboard line chart."""
    from apps.interviews.models import Interview

    done = list(
        Interview.objects.filter(
            application__candidate=user, evaluation_status=Interview.EvaluationStatus.DONE, final_score__isnull=False
        ).order_by("-evaluated_at")[:limit]
    )[::-1]
    return {
        "type": "line", "label": _("Interview score"), "max": 10,
        "labels": [date_format(i.evaluated_at.date(), "SHORT_DATE_FORMAT") for i in done],
        "values": [i.final_score for i in done],
    }
