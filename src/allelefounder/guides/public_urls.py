"""Routes publiques du Centre d’aide."""

from django.urls import path

from . import views

app_name = "guides-public"

urlpatterns = [
    path("", views.public_help, name="index"),
    path("demander-un-acces/", views.request_access_help, name="request-access"),
    path("activer-son-compte/", views.activate_account_help, name="activate-account"),
    path("se-connecter/", views.login_help, name="login"),
    path("recuperer-son-acces/", views.recover_access_help, name="recover-access"),
]
