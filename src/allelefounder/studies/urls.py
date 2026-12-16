"""Routes du parcours de préparation des études."""

from django.urls import path

from . import views

app_name = "studies"

urlpatterns = [
    path("", views.study_list, name="list"),
    path("new/", views.study_create, name="create"),
    path("<uuid:public_id>/", views.study_detail, name="detail"),
    path("<uuid:public_id>/context/", views.study_context, name="context"),
    path(
        "<uuid:public_id>/context/tasks/status/",
        views.clinical_research_task_status,
        name="clinical-research-task-status",
    ),
    path(
        "<uuid:public_id>/context/preparation/preview/",
        views.analysis_preparation_preview,
        name="analysis-preparation-preview",
    ),
    path(
        "<uuid:public_id>/context/report/preview/",
        views.clinical_report_preview,
        name="clinical-report-preview",
    ),
    path(
        "<uuid:public_id>/context/report/preview/revisions/request/",
        views.clinical_revision_request,
        name="clinical-revision-request",
    ),
    path(
        "<uuid:public_id>/context/report/preview/revisions/<uuid:proposal_id>/status/",
        views.clinical_revision_status,
        name="clinical-revision-status",
    ),
    path(
        "<uuid:public_id>/context/report/preview/revisions/<uuid:proposal_id>/apply/",
        views.clinical_revision_apply,
        name="clinical-revision-apply",
    ),
    path(
        "<uuid:public_id>/context/report/preview/revisions/<uuid:proposal_id>/dismiss/",
        views.clinical_revision_dismiss,
        name="clinical-revision-dismiss",
    ),
    path(
        "<uuid:public_id>/context/bibliography/<uuid:reference_id>/dismiss/",
        views.bibliography_reference_dismiss,
        name="bibliography-reference-dismiss",
    ),
    path(
        "<uuid:public_id>/context/bibliography/<uuid:reference_id>/restore/",
        views.bibliography_reference_restore,
        name="bibliography-reference-restore",
    ),
    path("<uuid:public_id>/target/", views.target_variant, name="target"),
    path("<uuid:public_id>/families/", views.families, name="families"),
    path("<uuid:public_id>/groups/", views.groups, name="groups"),
    path("<uuid:public_id>/groups/add/", views.group_create, name="group-create"),
    path(
        "<uuid:public_id>/groups/<uuid:group_id>/",
        views.group_detail,
        name="group-detail",
    ),
    path(
        "<uuid:public_id>/groups/<uuid:group_id>/update/",
        views.group_update,
        name="group-update",
    ),
    path(
        "<uuid:public_id>/groups/<uuid:group_id>/approve/",
        views.group_approve,
        name="group-approve",
    ),
    path(
        "<uuid:public_id>/groups/<uuid:group_id>/new-version/",
        views.group_new_version,
        name="group-new-version",
    ),
    path(
        "<uuid:public_id>/groups/<uuid:group_id>/import-controls/",
        views.group_import_controls,
        name="group-import-controls",
    ),
    path(
        "<uuid:public_id>/families/add/",
        views.family_create,
        name="family-create",
    ),
    path(
        "<uuid:public_id>/families/<uuid:family_id>/delete/",
        views.family_delete,
        name="family-delete",
    ),
    path(
        "<uuid:public_id>/families/<uuid:family_id>/individuals/add/",
        views.individual_create,
        name="individual-create",
    ),
    path(
        "<uuid:public_id>/families/<uuid:family_id>/individuals/<uuid:individual_id>/",
        views.individual_edit,
        name="individual-edit",
    ),
]
