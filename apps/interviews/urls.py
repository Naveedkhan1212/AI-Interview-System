from django.urls import path

from . import views

app_name = "interviews"

urlpatterns = [
    path("ai-status/", views.ai_status, name="ai_status"),
    # Candidate
    path("start/<int:application_id>/", views.start_interview, name="start"),
    path("<int:pk>/prepare/", views.interview_prepare, name="prepare"),
    path("<int:pk>/status/", views.interview_status, name="status"),
    path("<int:pk>/retry/", views.interview_retry, name="retry"),
    path("<int:pk>/chat/", views.interview_chat, name="chat"),
    path("<int:pk>/chat/begin/", views.chat_begin, name="chat_begin"),
    path("<int:pk>/chat/answer/", views.chat_answer, name="chat_answer"),
    path("<int:pk>/chat/respond/", views.chat_respond, name="chat_respond"),
    path("<int:pk>/evaluation/status/", views.evaluation_status, name="evaluation_status"),
    path("<int:pk>/evaluation/retry/", views.evaluation_retry, name="evaluation_retry"),
    # Administrator
    path("manage/<int:pk>/reevaluate/", views.admin_reevaluate, name="admin_reevaluate"),
    path("manage/<int:pk>/", views.admin_interview_detail, name="admin_detail"),
]
