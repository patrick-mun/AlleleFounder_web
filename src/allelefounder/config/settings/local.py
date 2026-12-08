"""Réglages du développement local, toujours adossé à PostgreSQL."""

import os

from allelefounder.config.environment import boolean, csv, integer

from .base import *  # noqa: F403

DEBUG = boolean("DJANGO_DEBUG", default=True)
DEVELOPER_PREVIEW_ENABLED = boolean("DJANGO_DEVELOPER_PREVIEW", default=False)
DEVELOPER_PREVIEW_WRITE_ENABLED = boolean(
    "DJANGO_DEVELOPER_PREVIEW_WRITE_ENABLED", default=False
)
EVIDENCE_UPLOAD_ENABLED = boolean(
    "ALLELEFOUNDER_EVIDENCE_UPLOAD_ENABLED", default=False
)
EVIDENCE_STORAGE_ROOT = os.environ.get("ALLELEFOUNDER_EVIDENCE_STORAGE_ROOT")
EVIDENCE_MAX_UPLOAD_BYTES = integer(
    "ALLELEFOUNDER_EVIDENCE_MAX_UPLOAD_BYTES",
    default=10 * 1024 * 1024,
    minimum=1,
    maximum=100 * 1024 * 1024,
)
EVIDENCE_SCANNER_MODE = os.environ.get(
    "ALLELEFOUNDER_EVIDENCE_SCANNER_MODE", "unavailable"
)
ALLOWED_HOSTS = csv("DJANGO_ALLOWED_HOSTS") or ["localhost", "127.0.0.1"]
EMAIL_HOST = os.environ.get("DJANGO_EMAIL_HOST", "")
EMAIL_PORT = integer("DJANGO_EMAIL_PORT", default=1025, minimum=1, maximum=65535)
EMAIL_BACKEND = (
    "django.core.mail.backends.smtp.EmailBackend"
    if EMAIL_HOST
    else "django.core.mail.backends.console.EmailBackend"
)
EMAIL_USE_TLS = False
MFA_WEBAUTHN_ALLOW_INSECURE_ORIGIN = True
