from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    # Candidate
    path("", views.my_interviews, name="my_interviews"),
    path("disputes/", views.my_disputes, name="my_disputes"),
    path("<int:pk>/", views.report, name="report"),
    path("<int:interview_pk>/dispute/<int:question_pk>/", views.dispute_create, name="dispute_create"),
    # Administrator
    path("manage/", views.admin_interviews, name="admin_interviews"),
    path("manage/disputes/", views.admin_disputes, name="admin_disputes"),
    path("manage/disputes/<int:pk>/", views.admin_dispute_detail, name="admin_dispute_detail"),
    path("manage/<int:pk>/", views.admin_report, name="admin_report"),
]
