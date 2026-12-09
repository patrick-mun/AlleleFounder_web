"""Routes des étapes sources et preuves cibles."""

from django.urls import path

from . import views

app_name = "evidence"

urlpatterns = [
    path("<uuid:public_id>/sources/", views.sources, name="sources"),
    path(
        "<uuid:public_id>/sources/upload/",
        views.source_batch_upload,
        name="source-batch-upload",
    ),
    path(
        "<uuid:public_id>/sources/assignments/<uuid:assignment_id>/confirm/",
        views.assignment_confirm,
        name="assignment-confirm",
    ),
    path(
        "<uuid:public_id>/sources/assignments/<uuid:assignment_id>/deactivate/",
        views.assignment_deactivate,
        name="assignment-deactivate",
    ),
    path(
        "<uuid:public_id>/sources/assignments/<uuid:assignment_id>/qualify/",
        views.assignment_qualify,
        name="assignment-qualify",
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
