from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render


def home(request):
    """Temporary home page. Real dashboards arrive in Phase 4."""
    return render(request, "base/home.html")


def health(request):
    """Tells us if Django can talk to MySQL. Open /health/ in the browser."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        version = getattr(connection, "mysql_server_info", connection.vendor)
        return JsonResponse({"status": "ok", "database": "connected", "db_version": str(version)})
    except Exception as exc:  # show the reason so beginners can debug
        return JsonResponse({"status": "error", "database": "failed", "detail": str(exc)}, status=503)
