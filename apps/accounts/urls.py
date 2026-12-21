from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.SignInView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),  # POST only (safer)
    path("dashboard/", views.dashboard, name="dashboard"),
    path("admin-panel/", views.admin_home, name="admin_home"),
    path("candidates/", views.candidate_list, name="candidate_list"),
    path("candidate/", views.candidate_home, name="candidate_home"),
    path("profile/", views.profile, name="profile"),
    path("password-change/", views.ChangePasswordView.as_view(), name="password_change"),
]
