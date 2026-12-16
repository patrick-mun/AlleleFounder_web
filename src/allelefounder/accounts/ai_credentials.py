"""Chiffrement et cycle de vie des identifiants IA personnels."""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass

from cryptography.fernet import Fernet
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import AuditEvent, Organization, PersonalOpenAICredential, User
from .openai_connector import OpenAIConnectionResult, check_openai_connection


@dataclass(frozen=True)
class CredentialVerification:
    """Résultat métier de vérification et de conservation éventuelle."""

    connection: OpenAIConnectionResult
    credential: PersonalOpenAICredential | None


def _fernet() -> Fernet:
    encryption_secret = settings.AI_CREDENTIAL_ENCRYPTION_KEY or settings.SECRET_KEY
    domain_secret = f"allelefounder:personal-ai:{encryption_secret}"
    digest = hashlib.sha256(domain_secret.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_api_key(api_key: str) -> str:
    """Chiffre une clé avant toute écriture en base."""
    return _fernet().encrypt(api_key.encode("utf-8")).decode("ascii")


def decrypt_api_key(credential: PersonalOpenAICredential) -> str:
    """Déchiffre une clé uniquement dans le processus serveur."""
    return (
        _fernet().decrypt(credential.encrypted_api_key.encode("ascii")).decode("utf-8")
    )


def verify_personal_openai_credential(
    *,
    user: User,
    organization: Organization,
    api_key: str,
    project_id: str,
) -> CredentialVerification:
    """Teste une clé, puis conserve uniquement une connexion vérifiée."""
    existing = PersonalOpenAICredential.objects.filter(user=user).first()
    candidate_is_new = bool(api_key)
    candidate_key = api_key or (decrypt_api_key(existing) if existing else "")
    if not candidate_key:
        raise ValueError("Aucune clé OpenAI n’est disponible.")

    connection = check_openai_connection(
        api_key=candidate_key,
        project_id=project_id,
    )
    if connection.succeeded:
        credential = _store_verified_credential(
            user=user,
            organization=organization,
            api_key=candidate_key,
            project_id=project_id,
        )
        return CredentialVerification(connection=connection, credential=credential)

    if existing is not None and not candidate_is_new:
        existing.status = connection.outcome
        existing.last_checked_at = timezone.now()
        existing.save(update_fields=("status", "last_checked_at", "updated_at"))
    AuditEvent.objects.create(
        organization=organization,
        actor=user,
        action="personal_openai_credential.checked",
        target_type="user",
        target_id=str(user.pk),
        outcome=connection.outcome,
    )
    return CredentialVerification(connection=connection, credential=existing)


@transaction.atomic
def _store_verified_credential(
    *,
    user: User,
    organization: Organization,
    api_key: str,
    project_id: str,
) -> PersonalOpenAICredential:
    credential, _ = PersonalOpenAICredential.objects.update_or_create(
        user=user,
        defaults={
            "encrypted_api_key": encrypt_api_key(api_key),
            "key_hint": api_key[-4:],
            "project_id": project_id,
            "status": PersonalOpenAICredential.Status.VERIFIED,
            "last_checked_at": timezone.now(),
        },
    )
    AuditEvent.objects.create(
        organization=organization,
        actor=user,
        action="personal_openai_credential.verified",
        target_type="user",
        target_id=str(user.pk),
    )
    return credential


@transaction.atomic
def delete_personal_openai_credential(
    *, user: User, organization: Organization
) -> bool:
    """Supprime la clé personnelle et conserve seulement une trace d'action."""
    deleted, _ = PersonalOpenAICredential.objects.filter(user=user).delete()
    if deleted:
        AuditEvent.objects.create(
            organization=organization,
            actor=user,
            action="personal_openai_credential.deleted",
            target_type="user",
            target_id=str(user.pk),
        )
    return bool(deleted)
