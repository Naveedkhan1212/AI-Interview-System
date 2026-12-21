from django.urls import path

from . import views

app_name = "cv_analysis"

urlpatterns = [
    path("", views.cv_manage, name="cv_manage"),
    path("download/", views.cv_download, name="cv_download"),
    path("delete/", views.cv_delete, name="cv_delete"),
    path("candidate/<int:user_id>/", views.admin_cv_download, name="admin_cv_download"),
]
