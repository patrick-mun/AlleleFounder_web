"""Routes du lancement et du suivi des analyses simulées."""

from django.urls import path

from . import views

app_name = "analyses"

urlpatterns = [
    path("", views.analysis_list, name="list"),
    path("launch/<uuid:snapshot_id>/", views.launch, name="launch"),
    path("<uuid:public_id>/", views.detail, name="detail"),
    path("<uuid:public_id>/resume/", views.resume, name="resume"),
]
