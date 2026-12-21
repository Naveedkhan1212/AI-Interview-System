from django.urls import path

from . import views

app_name = "jobs"

urlpatterns = [
    # Candidate
    path("", views.job_list, name="job_list"),
    path("<int:pk>/", views.job_detail, name="job_detail"),
    path("<int:pk>/apply/", views.apply, name="apply"),
    path("applications/", views.my_applications, name="my_applications"),
    # Administrator
    path("manage/", views.admin_job_list, name="admin_job_list"),
    path("manage/new/", views.admin_job_create, name="admin_job_create"),
    path("manage/applications/", views.admin_applications, name="admin_applications"),
    path("manage/applications/<int:pk>/", views.admin_application_detail, name="admin_application_detail"),
    path("manage/<int:pk>/", views.admin_job_detail, name="admin_job_detail"),
    path("manage/<int:pk>/edit/", views.admin_job_edit, name="admin_job_edit"),
    path("manage/<int:pk>/delete/", views.admin_job_delete, name="admin_job_delete"),
]
