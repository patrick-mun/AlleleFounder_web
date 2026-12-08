"""Routes des étapes sources et preuves cibles."""

from django.urls import path

from . import views

app_name = "evidence"

urlpatterns = [
    path("<uuid:public_id>/sources/", views.sources, name="sources"),
    path("<uuid:public_id>/sources/upload/", views.source_upload, name="upload"),
    path(
        "<uuid:public_id>/sources/<uuid:source_id>/assign/",
        views.source_assign,
        name="assign",
    ),
    path(
        "<uuid:public_id>/sources/links/<uuid:link_id>/remove/",
        views.source_unassign,
        name="unassign",
    ),
    path("<uuid:public_id>/genotypes/", views.genotypes, name="genotypes"),
    path(
        "<uuid:public_id>/genotypes/<uuid:individual_id>/",
        views.genotype_edit,
        name="genotype-edit",
    ),
]
