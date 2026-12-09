"""Routes du lancement et du suivi des analyses simulées."""

from django.urls import path

from . import views

app_name = "analyses"

urlpatterns = [
    path("", views.analysis_list, name="list"),
    path("catalogue/", views.catalog, name="catalog"),
    path("plans/", views.plan_list, name="plan-list"),
    path(
        "plans/prepare/<uuid:snapshot_id>/",
        views.plan_prepare,
        name="plan-prepare",
    ),
    path("plans/<uuid:public_id>/", views.plan_detail, name="plan-detail"),
    path(
        "plans/<uuid:public_id>/decide/",
        views.plan_decide,
        name="plan-decide",
    ),
    path("plans/<uuid:plan_id>/launch/", views.launch, name="launch"),
    path("<uuid:public_id>/", views.detail, name="detail"),
    path("<uuid:public_id>/resume/", views.resume, name="resume"),
]
