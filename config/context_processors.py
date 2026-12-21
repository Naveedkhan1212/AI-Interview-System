from django.conf import settings


def limits(request):
    """Makes upload limits available inside templates."""
    return {"CV_MAX_UPLOAD_MB": settings.CV_MAX_UPLOAD_MB, "CV_MAX_PAGES": settings.CV_MAX_PAGES}


def review_counts(request):
    """Lets the administrator sidebar show how many score disputes are waiting."""
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated and getattr(user, "role", "") == "ADMIN":
        from apps.reports.models import ScoreDispute

        return {"open_disputes": ScoreDispute.objects.filter(status=ScoreDispute.Status.OPEN).count()}
    return {}
