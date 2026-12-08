"""Routes de vérification et de gel des entrées V2."""

from django.urls import path

from . import views

app_name = "snapshots"

urlpatterns = [
    path("snapshots/", views.snapshot_list, name="list"),
    path("snapshots/<uuid:snapshot_id>/", views.detail, name="detail"),
    path(
        "snapshots/<uuid:snapshot_id>/approve/",
        views.approve,
        name="approve",
    ),
    path(
        "snapshots/<uuid:snapshot_id>/files/<str:file_name>/",
        views.download_artifact,
        name="download-artifact",
    ),
    path("<uuid:public_id>/review/", views.review, name="review"),
    path(
        "<uuid:public_id>/review/files/<str:file_name>/",
        views.download_preview,
        name="download-preview",
    ),
    path("<uuid:public_id>/freeze/", views.freeze, name="freeze"),
    path("<uuid:public_id>/freeze/prepare/", views.prepare, name="prepare"),
]
