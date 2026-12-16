"""Routes du Centre d’aide dans l’espace authentifié."""

from django.urls import path

from . import views

app_name = "guides-app"

urlpatterns = [
    path("", views.app_help, name="index"),
    path("etudes/contexte/", views.study_context_help, name="study-context"),
    path(
        "etudes/contexte/synthese-bibliographique/",
        views.clinical_synthesis_help,
        name="clinical-synthesis",
    ),
    path("etudes/cible/", views.target_variant_help, name="target-variant"),
    path("etudes/familles/", views.families_help, name="families"),
    path("etudes/groupes/", views.groups_help, name="groups"),
    path("etudes/sources/", views.sources_help, name="sources"),
    path("etudes/genotypes/", views.genotypes_help, name="genotypes"),
    path("etudes/verification/", views.review_help, name="review"),
    path("etudes/gel/", views.freeze_help, name="freeze"),
    path("analyses/suivi/", views.analyses_help, name="analyses"),
    path(
        "analyses/catalogue/",
        views.analysis_catalog_help,
        name="analysis-catalog",
    ),
]
