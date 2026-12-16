"""Modèles de préparation d'une étude familiale synthétique."""

from __future__ import annotations

import uuid
from urllib.parse import urlparse

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models

from allelefounder.accounts.models import Organization

from .clinical_text import (
    CLINICAL_DESCRIPTION_MAX_CHARACTERS,
    CLINICAL_DESCRIPTION_MAX_WORDS,
    CLINICAL_DESCRIPTION_MIN_WORDS,
    clinical_description_word_count,
)

stable_identifier = RegexValidator(
    regex=r"^[A-Za-z0-9][A-Za-z0-9._-]*$",
    message=(
        "Utilisez uniquement des lettres, chiffres, points, tirets ou "
        "tirets bas, sans espace."
    ),
)
allele_validator = RegexValidator(
    regex=r"^[ACGT]+$",
    message="Utilisez uniquement les bases A, C, G et T.",
)
rsid_validator = RegexValidator(
    regex=r"^rs[0-9]+$",
    message="L’identifiant dbSNP doit commencer par « rs » suivi de chiffres.",
)
pmid_validator = RegexValidator(
    regex=r"^[0-9]+$",
    message="Le PMID doit contenir uniquement des chiffres.",
)
pmcid_validator = RegexValidator(
    regex=r"^PMC[0-9]+$",
    message="Le PMCID doit commencer par « PMC » suivi de chiffres.",
)
sha256_validator = RegexValidator(
    regex=r"^[0-9a-f]{64}$",
    message="L’empreinte doit être un SHA-256 hexadécimal en minuscules.",
)

OPEN_ACCESS_BIBLIOGRAPHY_HOSTS = frozenset(
    {
        "europepmc.org",
        "pmc.ncbi.nlm.nih.gov",
        "www.ebi.ac.uk",
    }
)


class Study(models.Model):
    """Brouillon versionné appartenant à une organisation."""

    class Assembly(models.TextChoices):
        GRCH37 = "GRCh37", "GRCh37"
        GRCH38 = "GRCh38", "GRCh38"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Brouillon"

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="studies"
    )
    code = models.CharField(
        "code projet", max_length=80, validators=[stable_identifier]
    )
    name = models.CharField("nom affiché", max_length=180)
    description = models.TextField("description courte", max_length=1200, blank=True)
    internal_reference = models.CharField(
        "référence interne", max_length=120, blank=True
    )
    functional_owner = models.CharField(
        "responsable fonctionnel", max_length=180, blank=True
    )
    assembly = models.CharField("assemblage", max_length=12, choices=Assembly.choices)
    status = models.CharField(
        "état", max_length=16, choices=Status.choices, default=Status.DRAFT
    )
    revision = models.PositiveIntegerField("révision", default=1)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_studies",
    )
    created_at = models.DateTimeField("créée le", auto_now_add=True)
    updated_at = models.DateTimeField("modifiée le", auto_now=True)

    class Meta:
        ordering = ("-updated_at", "code")
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "code"), name="unique_study_code_per_org"
            )
        ]
        indexes = [models.Index(fields=("organization", "status", "updated_at"))]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class StudyRevisionEvent(models.Model):
    """Historique minimal d'un brouillon, sans copie de donnée métier."""

    study = models.ForeignKey(
        Study, on_delete=models.CASCADE, related_name="revision_events"
    )
    revision = models.PositiveIntegerField()
    action = models.CharField(max_length=80)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="study_revision_events",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-revision",)
        constraints = [
            models.UniqueConstraint(
                fields=("study", "revision"), name="unique_event_per_study_revision"
            )
        ]


class StudyClinicalContext(models.Model):
    """Description clinique publique destinée au futur rapport de l’étude."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Brouillon — validation requise"
        VALIDATED = "VALIDATED", "Validé"

    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="study_clinical_contexts",
    )
    study = models.OneToOneField(
        Study,
        on_delete=models.CASCADE,
        related_name="clinical_context",
    )
    syndrome_name = models.CharField(
        "syndrome ou maladie",
        max_length=240,
        blank=True,
    )
    gene_symbol = models.CharField(
        "gène étudié",
        max_length=80,
        blank=True,
        validators=[stable_identifier],
    )
    phenotype_terms = models.CharField(
        "termes phénotypiques",
        max_length=1000,
        blank=True,
    )
    clinical_description = models.TextField(
        "synthèse clinique et scientifique destinée au rapport",
        max_length=CLINICAL_DESCRIPTION_MAX_CHARACTERS,
        blank=True,
    )
    synthesis_outline = models.JSONField(default=list, blank=True)
    synthesis_comparative_tables = models.JSONField(default=list, blank=True)
    synthesis_citation_order = models.JSONField(default=list, blank=True)
    synthesis_corpus_sha256 = models.CharField(
        max_length=64,
        blank=True,
        validators=[sha256_validator],
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="updated_study_clinical_contexts",
    )
    validated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="validated_study_clinical_contexts",
        null=True,
        blank=True,
    )
    validated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=~(models.Q(syndrome_name="") & models.Q(gene_symbol="")),
                name="clinical_context_has_search_identity",
            )
        ]

    def clean(self) -> None:
        """Normalise les libellés et protège la frontière d’organisation."""
        self.syndrome_name = self.syndrome_name.strip()
        self.gene_symbol = self.gene_symbol.strip().upper()
        self.phenotype_terms = self.phenotype_terms.strip()
        self.clinical_description = self.clinical_description.strip()
        errors: dict[str, str] = {}
        if not self.syndrome_name and not self.gene_symbol:
            errors["__all__"] = (
                "Renseignez au moins un syndrome, une maladie ou un gène étudié."
            )
        if self.study_id and self.organization_id != self.study.organization_id:
            errors["organization"] = "L’organisation doit être celle de l’étude."
        if self.status == self.Status.VALIDATED:
            if not self.clinical_description:
                errors["clinical_description"] = (
                    "La description clinique doit être renseignée avant validation."
                )
            else:
                word_count = clinical_description_word_count(self.clinical_description)
                if not (
                    CLINICAL_DESCRIPTION_MIN_WORDS
                    <= word_count
                    <= CLINICAL_DESCRIPTION_MAX_WORDS
                ):
                    errors["clinical_description"] = (
                        "La description clinique validée doit contenir entre "
                        "1 000 et 3 000 mots."
                    )
            if not self.validated_by_id or not self.validated_at:
                errors["status"] = "La validation doit conserver son auteur et sa date."
        if errors:
            raise ValidationError(errors)


class StudyBibliographyReference(models.Model):
    """Référence ouverte vérifiable rattachée au contexte clinique."""

    class Provider(models.TextChoices):
        NCBI_PMC = "NCBI_PMC", "PubMed Central"
        EUROPE_PMC = "EUROPE_PMC", "Europe PMC"
        PUBMED = "PUBMED", "PubMed"
        MANUAL = "MANUAL", "Saisie contrôlée"

    class VerificationStatus(models.TextChoices):
        TO_REVIEW = "TO_REVIEW", "À vérifier"
        VERIFIED = "VERIFIED", "Identité confirmée"
        FAILED = "FAILED", "Vérification en échec"

    class AccessStatus(models.TextChoices):
        TO_REVIEW = "TO_REVIEW", "Accès à vérifier"
        OPEN = "OPEN", "Texte intégral libre"
        UNAVAILABLE = "UNAVAILABLE", "Texte intégral indisponible"

    class PublicationStatus(models.TextChoices):
        UNKNOWN = "UNKNOWN", "Statut éditorial à vérifier"
        CURRENT = "CURRENT", "Publication active"
        CORRECTED = "CORRECTED", "Publication corrigée"
        RETRACTED = "RETRACTED", "Publication rétractée"

    class SynthesisRole(models.TextChoices):
        CORE_TARGET = "CORE_TARGET", "Cœur de la question"
        GENERAL_SYNDROME = "GENERAL_SYNDROME", "Contexte général du syndrome"
        COMPARATOR = "COMPARATOR", "Comparateur"
        EXCLUDED = "EXCLUDED", "Hors périmètre de la synthèse"

    class FullTextStatus(models.TextChoices):
        PENDING = "PENDING", "À préparer"
        AVAILABLE = "AVAILABLE", "Texte intégral analysé"
        ABSTRACT_ONLY = "ABSTRACT_ONLY", "Résumé seulement"

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="study_bibliography_references",
    )
    study = models.ForeignKey(
        Study,
        on_delete=models.CASCADE,
        related_name="bibliography_references",
    )
    clinical_context = models.ForeignKey(
        StudyClinicalContext,
        on_delete=models.CASCADE,
        related_name="bibliography_references",
    )
    provider = models.CharField(max_length=16, choices=Provider.choices)
    provider_identifier = models.CharField(max_length=180)
    discovery_sources = models.JSONField(default=list, blank=True)
    title = models.CharField(max_length=500)
    authors = models.CharField(max_length=1000)
    publication_year = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1800)]
    )
    pmid = models.CharField(
        max_length=16,
        blank=True,
        validators=[pmid_validator],
    )
    pmcid = models.CharField(
        max_length=24,
        blank=True,
        validators=[pmcid_validator],
    )
    doi = models.CharField(max_length=255, blank=True)
    abstract = models.TextField("résumé public", max_length=12000, blank=True)
    full_text_url = models.URLField(max_length=1000)
    synthesis_role = models.CharField(
        max_length=24,
        choices=SynthesisRole.choices,
        default=SynthesisRole.GENERAL_SYNDROME,
    )
    full_text_status = models.CharField(
        max_length=16,
        choices=FullTextStatus.choices,
        default=FullTextStatus.PENDING,
    )
    full_text_license = models.CharField(max_length=240, blank=True)
    full_text_sections = models.JSONField(default=list, blank=True)
    full_text_sha256 = models.CharField(
        max_length=64,
        blank=True,
        validators=[sha256_validator],
    )
    full_text_word_count = models.PositiveIntegerField(default=0)
    full_text_retrieved_at = models.DateTimeField(null=True, blank=True)
    evidence_card = models.JSONField(default=dict, blank=True)
    evidence_card_sha256 = models.CharField(
        max_length=64,
        blank=True,
        validators=[sha256_validator],
    )
    verification_status = models.CharField(
        max_length=16,
        choices=VerificationStatus.choices,
        default=VerificationStatus.TO_REVIEW,
    )
    access_status = models.CharField(
        max_length=16,
        choices=AccessStatus.choices,
        default=AccessStatus.TO_REVIEW,
    )
    publication_status = models.CharField(
        max_length=16,
        choices=PublicationStatus.choices,
        default=PublicationStatus.UNKNOWN,
    )
    claims = models.TextField("affirmations associées", max_length=3000, blank=True)
    is_in_current_corpus = models.BooleanField(default=True)
    is_selected = models.BooleanField(default=False)
    is_dismissed = models.BooleanField(default=False)
    dismissed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="dismissed_study_bibliography_references",
        null=True,
        blank=True,
    )
    dismissed_at = models.DateTimeField(null=True, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    identity_checked_at = models.DateTimeField(null=True, blank=True)
    access_checked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-is_selected", "sort_order", "-publication_year", "title")
        constraints = [
            models.UniqueConstraint(
                fields=("study", "pmid"),
                condition=~models.Q(pmid=""),
                name="unique_bibliography_pmid_per_study",
            ),
            models.UniqueConstraint(
                fields=("study", "pmcid"),
                condition=~models.Q(pmcid=""),
                name="unique_bibliography_pmcid_per_study",
            ),
        ]
        indexes = [
            models.Index(
                fields=("organization", "study", "is_selected"),
                name="studies_bib_org_study_idx",
            ),
            models.Index(
                fields=("organization", "study", "is_dismissed"),
                name="studies_bib_visibility_idx",
            ),
            models.Index(
                fields=("organization", "study", "is_in_current_corpus"),
                name="studies_bib_current_idx",
            ),
        ]

    @property
    def can_be_cited(self) -> bool:
        """Indique si la référence peut soutenir le texte du rapport."""
        return (
            self.is_in_current_corpus
            and not self.is_dismissed
            and self.verification_status == self.VerificationStatus.VERIFIED
            and self.access_status == self.AccessStatus.OPEN
            and self.publication_status
            in (self.PublicationStatus.CURRENT, self.PublicationStatus.CORRECTED)
        )

    @property
    def discovery_source_labels(self) -> tuple[str, ...]:
        """Expose des libellés stables sans laisser le gabarit interpréter le JSON."""
        labels = dict(self.Provider.choices)
        return tuple(
            labels[source] for source in self.discovery_sources if source in labels
        )

    def clean(self) -> None:
        """Vérifie le tenant, les identifiants et la destination en accès libre."""
        self.provider_identifier = self.provider_identifier.strip()
        self.title = self.title.strip()
        self.authors = self.authors.strip()
        self.pmid = self.pmid.strip()
        self.pmcid = self.pmcid.strip().upper()
        self.doi = self.doi.strip()
        self.abstract = self.abstract.strip()
        self.claims = self.claims.strip()
        errors: dict[str, str] = {}
        allowed_sources = set(self.Provider.values)
        if not self.discovery_sources and self.provider:
            self.discovery_sources = [self.provider]
        if not isinstance(self.discovery_sources, list) or any(
            source not in allowed_sources for source in self.discovery_sources
        ):
            errors["discovery_sources"] = (
                "Chaque provenance bibliographique doit être reconnue."
            )
        else:
            self.discovery_sources = list(dict.fromkeys(self.discovery_sources))
        if self.study_id and self.organization_id != self.study.organization_id:
            errors["organization"] = "L’organisation doit être celle de l’étude."
        if self.clinical_context_id:
            if self.clinical_context.study_id != self.study_id:
                errors["clinical_context"] = (
                    "Le contexte clinique doit appartenir à l’étude."
                )
            elif self.clinical_context.organization_id != self.organization_id:
                errors["clinical_context"] = (
                    "Le contexte clinique doit appartenir à l’organisation."
                )
        parsed_url = urlparse(self.full_text_url)
        if (
            parsed_url.scheme != "https"
            or parsed_url.hostname not in OPEN_ACCESS_BIBLIOGRAPHY_HOSTS
        ):
            errors["full_text_url"] = (
                "Le texte intégral doit utiliser une archive ouverte approuvée."
            )
        if self.verification_status == self.VerificationStatus.VERIFIED and (
            not self.identity_checked_at or not self.pmid or not self.pmcid
        ):
            errors["verification_status"] = (
                "La vérification exige PMID, PMCID et date de contrôle."
            )
        if self.access_status == self.AccessStatus.OPEN and not self.access_checked_at:
            errors["access_status"] = (
                "L’accès libre doit conserver la date de son contrôle."
            )
        if self.is_selected and not self.can_be_cited:
            errors["is_selected"] = (
                "Seule une source vérifiée, ouverte et non rétractée peut être citée."
            )
        if self.is_dismissed:
            if self.is_selected:
                errors["is_dismissed"] = (
                    "Une référence écartée ne peut pas rester sélectionnée."
                )
            if not self.dismissed_by_id or not self.dismissed_at:
                errors["is_dismissed"] = (
                    "Le retrait doit conserver son auteur et sa date."
                )
        elif self.dismissed_by_id or self.dismissed_at:
            errors["is_dismissed"] = (
                "Une référence visible ne doit pas conserver un retrait actif."
            )
        if errors:
            raise ValidationError(errors)


class ClinicalRevisionProposal(models.Model):
    """Demande IA bornée : explication en lecture seule ou révision contrôlée."""

    class RequestKind(models.TextChoices):
        EXPLANATION = "EXPLANATION", "Explication en lecture seule"
        REVISION = "REVISION", "Proposition de révision"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Préparation en cours"
        READY = "READY", "Proposition disponible"
        APPLIED = "APPLIED", "Appliquée"
        DISMISSED = "DISMISSED", "Refusée"
        FAILED = "FAILED", "Échec technique"
        STALE = "STALE", "Texte modifié"

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="clinical_revision_proposals",
    )
    study = models.ForeignKey(
        Study,
        on_delete=models.CASCADE,
        related_name="clinical_revision_proposals",
    )
    clinical_context = models.ForeignKey(
        StudyClinicalContext,
        on_delete=models.CASCADE,
        related_name="revision_proposals",
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="requested_clinical_revision_proposals",
    )
    source_description_sha256 = models.CharField(
        max_length=64,
        validators=[sha256_validator],
    )
    source_excerpt = models.TextField(max_length=6000)
    selection_start = models.PositiveIntegerField()
    selection_end = models.PositiveIntegerField()
    request_kind = models.CharField(
        max_length=16,
        choices=RequestKind.choices,
        default=RequestKind.REVISION,
    )
    instruction = models.TextField(max_length=1000)
    proposed_text = models.TextField(max_length=8000, blank=True)
    explanation_text = models.TextField(max_length=8000, blank=True)
    change_summary = models.TextField(max_length=1000, blank=True)
    model_name = models.CharField(max_length=120, blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    applied_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="applied_clinical_revision_proposals",
        null=True,
        blank=True,
    )
    applied_at = models.DateTimeField(null=True, blank=True)
    dismissed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="dismissed_clinical_revision_proposals",
        null=True,
        blank=True,
    )
    dismissed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(selection_end__gt=models.F("selection_start")),
                name="clinical_revision_has_nonempty_selection",
            )
        ]

    def clean(self) -> None:
        """Protège le tenant et les bornes sans exiger un texte encore courant."""
        self.instruction = self.instruction.strip()
        self.proposed_text = self.proposed_text.strip()
        self.change_summary = self.change_summary.strip()
        errors: dict[str, str] = {}
        if self.study_id and self.organization_id != self.study.organization_id:
            errors["organization"] = "L’organisation doit être celle de l’étude."
        if self.clinical_context_id:
            if self.clinical_context.study_id != self.study_id:
                errors["clinical_context"] = "Le contexte doit appartenir à l’étude."
            elif self.clinical_context.organization_id != self.organization_id:
                errors["clinical_context"] = (
                    "Le contexte doit appartenir à l’organisation."
                )
        if not self.source_excerpt:
            errors["source_excerpt"] = "Sélectionnez un passage à réviser."
        if not self.instruction:
            errors["instruction"] = "Décrivez la réponse attendue."
        if self.selection_end <= self.selection_start:
            errors["selection_end"] = "La sélection doit contenir du texte."
        if errors:
            raise ValidationError(errors)


class ClinicalResearchTask(models.Model):
    """Intention documentaire durable, traitée hors de la requête HTTP."""

    class Action(models.TextChoices):
        SEARCH_SOURCES = "SEARCH_SOURCES", "Recherche de sources ouvertes"
        GENERATE_DRAFT = "GENERATE_DRAFT", "Génération d’un brouillon sourcé"
        EXPLAIN_EXCERPT = "EXPLAIN_EXCERPT", "Explication accessible d’un passage"
        REVISE_EXCERPT = "REVISE_EXCERPT", "Révision ponctuelle d’un passage"

    class Status(models.TextChoices):
        READY = "READY", "En attente"
        LEASED = "LEASED", "En cours"
        SUCCEEDED = "SUCCEEDED", "Terminée"
        FAILED = "FAILED", "Échec technique"
        STALE = "STALE", "Contexte modifié"

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="clinical_research_tasks",
    )
    study = models.ForeignKey(
        Study,
        on_delete=models.CASCADE,
        related_name="clinical_research_tasks",
    )
    clinical_context = models.ForeignKey(
        StudyClinicalContext,
        on_delete=models.CASCADE,
        related_name="research_tasks",
    )
    revision_proposal = models.ForeignKey(
        ClinicalRevisionProposal,
        on_delete=models.CASCADE,
        related_name="tasks",
        null=True,
        blank=True,
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="requested_clinical_research_tasks",
    )
    action = models.CharField(max_length=24, choices=Action.choices)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.READY,
    )
    input_sha256 = models.CharField(max_length=64, validators=[sha256_validator])
    available_at = models.DateTimeField()
    lease_token = models.UUIDField(blank=True, null=True)
    lease_expires_at = models.DateTimeField(blank=True, null=True)
    delivery_count = models.PositiveIntegerField(default=0)
    error_code = models.CharField(max_length=80, blank=True)
    safe_diagnostic = models.TextField(max_length=600, blank=True)
    queued_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(blank=True, null=True)
    finished_at = models.DateTimeField(blank=True, null=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-queued_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("study", "action"),
                condition=models.Q(status__in=("READY", "LEASED")),
                name="unique_active_clinical_research_action",
            )
        ]
        indexes = [
            models.Index(
                fields=("status", "available_at"),
                name="studies_cli_status_0f6d79_idx",
            )
        ]

    def clean(self) -> None:
        """Protège le tenant et l’appartenance du contexte documentaire."""
        errors: dict[str, str] = {}
        if self.study_id and self.organization_id != self.study.organization_id:
            errors["organization"] = "L’organisation doit être celle de l’étude."
        if self.clinical_context_id:
            if self.clinical_context.study_id != self.study_id:
                errors["clinical_context"] = "Le contexte doit appartenir à l’étude."
            elif self.clinical_context.organization_id != self.organization_id:
                errors["clinical_context"] = (
                    "Le contexte doit appartenir à l’organisation."
                )
        if self.action in (
            self.Action.EXPLAIN_EXCERPT,
            self.Action.REVISE_EXCERPT,
        ):
            if self.revision_proposal_id is None:
                errors["revision_proposal"] = (
                    "Une assistance ponctuelle exige une demande associée."
                )
        elif self.revision_proposal_id is not None:
            errors["revision_proposal"] = (
                "Cette action ne doit pas référencer une proposition de révision."
            )
        if self.revision_proposal_id:
            if self.revision_proposal.study_id != self.study_id:
                errors["revision_proposal"] = (
                    "La proposition doit appartenir à l’étude."
                )
            elif self.revision_proposal.organization_id != self.organization_id:
                errors["revision_proposal"] = (
                    "La proposition doit appartenir à l’organisation."
                )
            expected_action = (
                self.Action.EXPLAIN_EXCERPT
                if self.revision_proposal.request_kind
                == ClinicalRevisionProposal.RequestKind.EXPLANATION
                else self.Action.REVISE_EXCERPT
            )
            if self.action != expected_action:
                errors["action"] = (
                    "L’action doit correspondre au type d’assistance demandé."
                )
        if errors:
            raise ValidationError(errors)


class StudyAnalysisPreparation(models.Model):
    """Brouillon déclaratif des analyses envisagées pour une étude."""

    class InheritanceMode(models.TextChoices):
        UNKNOWN = "UNKNOWN", "Indéterminé"
        AUTOSOMAL_DOMINANT = "AUTOSOMAL_DOMINANT", "Autosomique dominant"
        AUTOSOMAL_RECESSIVE = "AUTOSOMAL_RECESSIVE", "Autosomique récessif"
        X_LINKED = "X_LINKED", "Lié à l’X"
        MITOCHONDRIAL = "MITOCHONDRIAL", "Mitochondrial"

    class VariantEffect(models.TextChoices):
        UNKNOWN = "UNKNOWN", "Indéterminé"
        DOMINANT = "DOMINANT", "Dominant"
        RECESSIVE = "RECESSIVE", "Récessif"
        ADDITIVE = "ADDITIVE", "Additif"
        CODOMINANT = "CODOMINANT", "Codominant"

    class Penetrance(models.TextChoices):
        UNKNOWN = "UNKNOWN", "Inconnue"
        COMPLETE = "COMPLETE", "Complète"
        INCOMPLETE = "INCOMPLETE", "Incomplète"

    study = models.OneToOneField(
        Study, on_delete=models.CASCADE, related_name="analysis_preparation"
    )
    inheritance_mode = models.CharField(
        "mode de transmission",
        max_length=32,
        choices=InheritanceMode.choices,
        default=InheritanceMode.UNKNOWN,
    )
    variant_effect = models.CharField(
        "effet du variant",
        max_length=16,
        choices=VariantEffect.choices,
        default=VariantEffect.UNKNOWN,
    )
    penetrance = models.CharField(
        "pénétrance",
        max_length=16,
        choices=Penetrance.choices,
        default=Penetrance.UNKNOWN,
    )
    selected_analyses = models.JSONField(
        "analyses sélectionnées", default=list, blank=True
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="updated_analysis_preparations",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def clean(self) -> None:
        from .analysis_preparation import ANALYSIS_PREPARATION_BY_KEY

        errors: dict[str, str] = {}
        values = self.selected_analyses
        if not isinstance(values, list) or not all(
            isinstance(value, str) for value in values
        ):
            errors["selected_analyses"] = "La sélection d’analyses est invalide."
        elif len(values) != len(set(values)):
            errors["selected_analyses"] = (
                "Une analyse ne peut être choisie qu’une fois."
            )
        elif any(value not in ANALYSIS_PREPARATION_BY_KEY for value in values):
            errors["selected_analyses"] = "Une analyse sélectionnée est inconnue."
        if errors:
            raise ValidationError(errors)


class TargetVariant(models.Model):
    """Définition moléculaire autosomale mono-variant d'une étude."""

    class ValidationStatus(models.TextChoices):
        PENDING = "PENDING", "À confirmer"
        CONFIRMED = "CONFIRMED", "Confirmée"

    class ValidationMethod(models.TextChoices):
        SANGER = "SANGER", "Séquençage Sanger"
        TAQMAN = "TAQMAN", "Génotypage TaqMan"
        TARGETED_ASSAY = "TARGETED_ASSAY", "Autre analyse ciblée"
        OTHER = "OTHER", "Autre méthode documentée"

    study = models.OneToOneField(
        Study, on_delete=models.CASCADE, related_name="target_variant"
    )
    assembly = models.CharField(
        "assemblage", max_length=12, choices=Study.Assembly.choices
    )
    gene = models.CharField(max_length=80, validators=[stable_identifier])
    chromosome = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    position_bp = models.PositiveBigIntegerField(validators=[MinValueValidator(1)])
    ref = models.CharField("allèle REF", max_length=200, validators=[allele_validator])
    alt = models.CharField("allèle ALT", max_length=200, validators=[allele_validator])
    transcript = models.CharField(max_length=120)
    hgvs_c = models.CharField("HGVS c.", max_length=180)
    hgvs_p = models.CharField("HGVS p.", max_length=180, blank=True)
    project_variant_id = models.CharField(
        "identifiant projet", max_length=120, validators=[stable_identifier]
    )
    rsid = models.CharField(
        "rsID", max_length=40, validators=[rsid_validator], blank=True
    )
    validation_status = models.CharField(
        "validation interne de la cible",
        max_length=16,
        choices=ValidationStatus.choices,
        default=ValidationStatus.PENDING,
    )
    validation_method = models.CharField(
        "méthode de validation",
        max_length=24,
        choices=ValidationMethod.choices,
        blank=True,
    )
    validation_method_details = models.CharField(
        "précision sur la méthode", max_length=180, blank=True
    )
    validated_at = models.DateTimeField("cible validée le", blank=True, null=True)
    validation_reference = models.CharField(
        "référence interne de validation", max_length=180, blank=True
    )
    reference_source = models.CharField(
        "source externe de référence (facultative)", max_length=180, blank=True
    )
    reference_confirmed_at = models.DateTimeField(
        "source de référence consultée le", blank=True, null=True
    )
    annotation_source = models.CharField(
        "source externe d’annotation (facultative)", max_length=180, blank=True
    )
    annotation_confirmed_at = models.DateTimeField(
        "source d’annotation consultée le", blank=True, null=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(chromosome__gte=1, chromosome__lte=22),
                name="target_chromosome_is_autosomal",
            ),
            models.CheckConstraint(
                condition=~models.Q(ref=models.F("alt")),
                name="target_ref_differs_from_alt",
            ),
        ]

    @property
    def is_validation_complete(self) -> bool:
        """Indique si la cible porte une validation interne exploitable."""
        if self.validation_status != self.ValidationStatus.CONFIRMED:
            return False
        if not self.validation_method or not self.validated_at:
            return False
        return not (
            self.validation_method == self.ValidationMethod.OTHER
            and not self.validation_method_details
        )

    def clean(self) -> None:
        errors: dict[str, str] = {}
        if self.study_id and self.assembly != self.study.assembly:
            errors["assembly"] = "L’assemblage doit être celui de l’étude."
        if self.chromosome and not 1 <= self.chromosome <= 22:
            errors["chromosome"] = "Le chromosome doit être compris entre 1 et 22."
        if self.ref and self.alt and self.ref == self.alt:
            errors["alt"] = "Les allèles REF et ALT doivent être différents."
        if self.hgvs_c and not self.hgvs_c.startswith("c."):
            errors["hgvs_c"] = "La notation doit commencer par « c. »."
        if self.hgvs_p and not self.hgvs_p.startswith("p."):
            errors["hgvs_p"] = "La notation doit commencer par « p. »."
        if self.validation_status == self.ValidationStatus.CONFIRMED:
            if not self.validation_method:
                errors["validation_method"] = (
                    "Indiquez la méthode utilisée pour confirmer la cible."
                )
            if not self.validated_at:
                errors["validated_at"] = "Indiquez la date de la validation interne."
            if (
                self.validation_method == self.ValidationMethod.OTHER
                and not self.validation_method_details
            ):
                errors["validation_method_details"] = (
                    "Précisez la méthode de validation utilisée."
                )
        if bool(self.reference_source) != bool(self.reference_confirmed_at):
            errors["reference_source"] = (
                "La source externe et sa date de consultation doivent être "
                "renseignées ensemble."
            )
        if bool(self.annotation_source) != bool(self.annotation_confirmed_at):
            errors["annotation_source"] = (
                "La source externe et sa date de consultation doivent être "
                "renseignées ensemble."
            )
        if errors:
            raise ValidationError(errors)


class Family(models.Model):
    """Famille identifiée par le futur FID du contrat moteur."""

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    study = models.ForeignKey(Study, on_delete=models.CASCADE, related_name="families")
    family_code = models.CharField("FID", max_length=80, validators=[stable_identifier])
    label = models.CharField("libellé", max_length=180, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("family_code",)
        constraints = [
            models.UniqueConstraint(
                fields=("study", "family_code"),
                name="unique_family_code_per_study",
            )
        ]

    def __str__(self) -> str:
        return self.family_code


class Individual(models.Model):
    """Individu déclaré sans donnée génétique ni inférence clinique."""

    class Sex(models.TextChoices):
        UNKNOWN = "UNKNOWN", "Inconnu"
        MALE = "MALE", "Masculin"
        FEMALE = "FEMALE", "Féminin"
        NOT_APPLICABLE = "NOT_APPLICABLE", "Non applicable"

    class ClinicalStatus(models.TextChoices):
        AFFECTED = "AFFECTED", "Atteint"
        UNAFFECTED = "UNAFFECTED", "Non atteint"
        UNKNOWN = "UNKNOWN", "Inconnu"
        NOT_REPORTED = "NOT_REPORTED", "Non renseigné"

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    study = models.ForeignKey(
        Study, on_delete=models.CASCADE, related_name="individuals", editable=False
    )
    family = models.ForeignKey(
        Family, on_delete=models.CASCADE, related_name="individuals"
    )
    individual_code = models.CharField(
        "IID", max_length=80, validators=[stable_identifier]
    )
    sample_id = models.CharField(
        "SAMPLE_ID", max_length=120, validators=[stable_identifier]
    )
    father = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="children_as_father",
        blank=True,
        null=True,
    )
    mother = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="children_as_mother",
        blank=True,
        null=True,
    )
    sex = models.CharField(max_length=20, choices=Sex.choices, default=Sex.UNKNOWN)
    clinical_status = models.CharField(
        max_length=20,
        choices=ClinicalStatus.choices,
        default=ClinicalStatus.NOT_REPORTED,
    )
    group_label = models.CharField(
        "groupe", max_length=80, validators=[stable_identifier]
    )
    array_batch = models.CharField(
        "lot de puce", max_length=80, validators=[stable_identifier], blank=True
    )
    notes_code = models.CharField(
        "code de note", max_length=80, validators=[stable_identifier], blank=True
    )
    include_genomewide = models.BooleanField("inclure au génome entier", default=True)
    include_target_chromosome = models.BooleanField(
        "inclure au chromosome cible", default=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("family__family_code", "individual_code")
        constraints = [
            models.UniqueConstraint(
                fields=("family", "individual_code"),
                name="unique_individual_code_per_family",
            ),
            models.UniqueConstraint(
                fields=("study", "sample_id"), name="unique_sample_id_per_study"
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(father__isnull=True) | ~models.Q(father=models.F("id"))
                ),
                name="individual_not_own_father",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(mother__isnull=True) | ~models.Q(mother=models.F("id"))
                ),
                name="individual_not_own_mother",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(father__isnull=True)
                    | models.Q(mother__isnull=True)
                    | ~models.Q(father=models.F("mother"))
                ),
                name="individual_parents_are_distinct",
            ),
        ]

    def clean(self) -> None:
        errors: dict[str, str] = {}
        if self.family_id:
            self.study = self.family.study
        if self.pk and self.father_id == self.pk:
            errors["father"] = "Un individu ne peut pas être son propre père."
        if self.pk and self.mother_id == self.pk:
            errors["mother"] = "Un individu ne peut pas être sa propre mère."
        if self.father_id and self.mother_id == self.father_id:
            errors["mother"] = "Le père et la mère doivent être distincts."
        if self.father_id:
            if self.father.family_id != self.family_id:
                errors["father"] = "Le père doit appartenir à la même famille."
            elif self.father.sex == self.Sex.FEMALE:
                errors["father"] = "Un individu déclaré féminin ne peut pas être père."
        if self.mother_id:
            if self.mother.family_id != self.family_id:
                errors["mother"] = "La mère doit appartenir à la même famille."
            elif self.mother.sex == self.Sex.MALE:
                errors["mother"] = "Un individu déclaré masculin ne peut pas être mère."
        if self.father_id and self._is_descendant(self.father):
            errors["father"] = "Cette relation créerait un cycle d’ascendance."
        if self.mother_id and self._is_descendant(self.mother):
            errors["mother"] = "Cette relation créerait un cycle d’ascendance."
        if errors:
            raise ValidationError(errors)

    def _is_descendant(self, candidate: Individual | None) -> bool:
        """Détecte si un parent proposé descend déjà de l'individu."""
        if self.pk is None or candidate is None:
            return False
        pending = [candidate]
        visited: set[int] = set()
        while pending:
            current = pending.pop()
            if current.pk == self.pk:
                return True
            if current.pk is None or current.pk in visited:
                continue
            visited.add(current.pk)
            if current.father_id:
                pending.append(current.father)
            if current.mother_id:
                pending.append(current.mother)
        return False

    def __str__(self) -> str:
        return f"{self.family.family_code}/{self.individual_code}"


class BiologicalSample(models.Model):
    """Échantillon biologique préparé sans déplacer le contrat historique."""

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="biological_samples"
    )
    study = models.ForeignKey(
        Study, on_delete=models.CASCADE, related_name="biological_samples"
    )
    individual = models.ForeignKey(
        Individual, on_delete=models.CASCADE, related_name="biological_samples"
    )
    sample_id = models.CharField(
        "SAMPLE_ID", max_length=120, validators=[stable_identifier]
    )
    is_primary = models.BooleanField("échantillon principal", default=True)
    is_active = models.BooleanField("actif", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = (
            "individual__family__family_code",
            "individual__individual_code",
            "sample_id",
        )
        constraints = [
            models.UniqueConstraint(
                fields=("study", "sample_id"),
                name="unique_biological_sample_id_per_study",
            ),
            models.UniqueConstraint(
                fields=("individual",),
                condition=models.Q(is_active=True, is_primary=True),
                name="unique_active_primary_sample_per_individual",
            ),
        ]
        indexes = [models.Index(fields=("organization", "study", "is_active"))]

    def clean(self) -> None:
        """Vérifie les frontières de tenant et l'appartenance à l'étude."""
        errors: dict[str, str] = {}
        if self.study_id and self.organization_id != self.study.organization_id:
            errors["organization"] = "L’organisation doit être celle de l’étude."
        if self.individual_id and self.individual.study_id != self.study_id:
            errors["individual"] = "L’individu doit appartenir à cette étude."
        if errors:
            raise ValidationError(errors)

    def __str__(self) -> str:
        return self.sample_id


class SampleExternalIdentifier(models.Model):
    """Référence d'un système externe associée à un échantillon biologique."""

    class IdentifierType(models.TextChoices):
        LAB_SAMPLE = "LAB_SAMPLE", "Référence d’échantillon du laboratoire"
        TUBE = "TUBE", "Tube"
        PLATE = "PLATE", "Plaque"
        WELL = "WELL", "Puits"
        LEGACY = "LEGACY", "Ancien identifiant"
        SOURCE_SYSTEM = "SOURCE_SYSTEM", "Système source"
        OTHER = "OTHER", "Autre référence documentée"

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="sample_external_identifiers",
    )
    study = models.ForeignKey(
        Study,
        on_delete=models.CASCADE,
        related_name="sample_external_identifiers",
    )
    sample = models.ForeignKey(
        BiologicalSample,
        on_delete=models.CASCADE,
        related_name="external_identifiers",
    )
    identifier_type = models.CharField(
        "type de référence", max_length=24, choices=IdentifierType.choices
    )
    issuer = models.CharField("émetteur", max_length=180)
    value = models.CharField("référence externe", max_length=180)
    is_active = models.BooleanField("active", default=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_sample_external_identifiers",
    )
    created_at = models.DateTimeField("enregistrée le", auto_now_add=True)
    deactivated_at = models.DateTimeField("désactivée le", null=True, blank=True)

    class Meta:
        ordering = ("issuer", "identifier_type", "value")
        constraints = [
            models.UniqueConstraint(
                fields=("study", "identifier_type", "issuer", "value"),
                condition=models.Q(is_active=True),
                name="unique_active_external_sample_id",
            )
        ]
        indexes = [
            models.Index(fields=("organization", "study", "is_active")),
            models.Index(fields=("sample", "is_active")),
        ]

    def clean(self) -> None:
        """Vérifie le tenant, l'étude et normalise les espaces de bord."""
        self.issuer = self.issuer.strip()
        self.value = self.value.strip()
        errors: dict[str, str] = {}
        if not self.issuer:
            errors["issuer"] = "Indiquez l’émetteur de cette référence."
        if not self.value:
            errors["value"] = "Indiquez la référence externe."
        if self.study_id and self.organization_id != self.study.organization_id:
            errors["organization"] = "L’organisation doit être celle de l’étude."
        if self.sample_id:
            if self.sample.study_id != self.study_id:
                errors["sample"] = "L’échantillon doit appartenir à cette étude."
            elif self.sample.organization_id != self.organization_id:
                errors["sample"] = "L’échantillon doit appartenir à l’organisation."
        if errors:
            raise ValidationError(errors)

    def __str__(self) -> str:
        return f"{self.issuer} — {self.value}"


class AnalyticalGroup(models.Model):
    """Version approuvable d'un rôle analytique explicite dans une étude."""

    class Role(models.TextChoices):
        STUDIED = "STUDIED", "Groupe étudié ou familles porteuses"
        INDEPENDENT_CONTROL = "INDEPENDENT_CONTROL", "Témoins indépendants"
        DESCRIPTIVE = "DESCRIPTIVE", "Groupe descriptif"
        EXCLUDED = "EXCLUDED", "Exclus de l’analyse principale"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Brouillon"
        APPROVED = "APPROVED", "Approuvé"
        SUPERSEDED = "SUPERSEDED", "Remplacé"

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="analytical_groups"
    )
    study = models.ForeignKey(
        Study, on_delete=models.CASCADE, related_name="analytical_groups"
    )
    group_code = models.CharField(
        "code GROUP_LABEL", max_length=80, validators=[stable_identifier]
    )
    version = models.PositiveIntegerField(default=1)
    label = models.CharField("libellé", max_length=180)
    role = models.CharField(max_length=32, choices=Role.choices)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.DRAFT
    )
    supersedes = models.OneToOneField(
        "self",
        on_delete=models.PROTECT,
        related_name="superseded_by",
        null=True,
        blank=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_analytical_groups",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="approved_analytical_groups",
        null=True,
        blank=True,
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    superseded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("group_code", "-version")
        constraints = [
            models.UniqueConstraint(
                fields=("study", "group_code", "version"),
                name="unique_analytical_group_version",
            ),
            models.UniqueConstraint(
                fields=("study", "group_code"),
                condition=models.Q(status="DRAFT"),
                name="unique_draft_analytical_group",
            ),
            models.UniqueConstraint(
                fields=("study", "group_code"),
                condition=models.Q(status="APPROVED"),
                name="unique_approved_analytical_group",
            ),
        ]
        indexes = [models.Index(fields=("organization", "study", "status", "role"))]

    def clean(self) -> None:
        """Vérifie la frontière organisationnelle et la chaîne de versions."""
        self.group_code = self.group_code.strip().upper()
        self.label = self.label.strip()
        errors: dict[str, str] = {}
        if self.study_id and self.organization_id != self.study.organization_id:
            errors["organization"] = "L’organisation doit être celle de l’étude."
        if not self.label:
            errors["label"] = "Indiquez un libellé pour ce groupe."
        if self.supersedes_id:
            if self.supersedes.study_id != self.study_id:
                errors["supersedes"] = (
                    "La version précédente doit appartenir à l’étude."
                )
            elif self.supersedes.group_code != self.group_code:
                errors["supersedes"] = (
                    "Le code du groupe doit rester stable entre les versions."
                )
            elif self.version != self.supersedes.version + 1:
                errors["version"] = (
                    "La version doit suivre immédiatement la précédente."
                )
        if errors:
            raise ValidationError(errors)

    def __str__(self) -> str:
        return f"{self.group_code} v{self.version}"


class GroupMembership(models.Model):
    """Appartenance explicite d'un échantillon à une version de groupe."""

    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="group_memberships"
    )
    study = models.ForeignKey(
        Study, on_delete=models.CASCADE, related_name="group_memberships"
    )
    group = models.ForeignKey(
        AnalyticalGroup, on_delete=models.CASCADE, related_name="memberships"
    )
    sample = models.ForeignKey(
        BiologicalSample, on_delete=models.PROTECT, related_name="group_memberships"
    )
    added_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_group_memberships",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = (
            "sample__individual__family__family_code",
            "sample__individual__individual_code",
        )
        constraints = [
            models.UniqueConstraint(
                fields=("group", "sample"), name="unique_sample_per_group_version"
            )
        ]
        indexes = [models.Index(fields=("organization", "study", "group"))]

    def clean(self) -> None:
        """Refuse toute appartenance croisant étude, organisation ou GROUP_LABEL."""
        errors: dict[str, str] = {}
        if self.study_id and self.organization_id != self.study.organization_id:
            errors["organization"] = "L’organisation doit être celle de l’étude."
        if self.group_id:
            if self.group.study_id != self.study_id:
                errors["group"] = "Le groupe doit appartenir à cette étude."
            elif self.group.organization_id != self.organization_id:
                errors["group"] = "Le groupe doit appartenir à l’organisation."
        if self.sample_id:
            if self.sample.study_id != self.study_id:
                errors["sample"] = "L’échantillon doit appartenir à cette étude."
            elif self.sample.organization_id != self.organization_id:
                errors["sample"] = "L’échantillon doit appartenir à l’organisation."
            elif (
                self.group_id
                and self.sample.individual.group_label != self.group.group_code
            ):
                errors["sample"] = (
                    "Le GROUP_LABEL historique de l’échantillon doit correspondre "
                    "au code explicite du groupe."
                )
        if errors:
            raise ValidationError(errors)
