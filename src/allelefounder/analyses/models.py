"""État durable des analyses simulées et de leur file transactionnelle."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q

from allelefounder.accounts.models import Organization
from allelefounder.snapshots.models import StudySnapshot
from allelefounder.studies.models import Study

stable_catalog_identifier = RegexValidator(
    regex=r"^[A-Za-z0-9][A-Za-z0-9._-]*$",
    message=(
        "Utilisez uniquement des lettres, chiffres, points, tirets ou "
        "tirets bas, sans espace."
    ),
)
sha256_validator = RegexValidator(
    regex=r"^[0-9a-f]{64}$",
    message="L’empreinte doit être un SHA-256 hexadécimal en minuscules.",
)
oci_digest_validator = RegexValidator(
    regex=r"^sha256:[0-9a-f]{64}$",
    message="Le digest de l’image doit utiliser le format sha256:<empreinte>.",
)
adapter_identifier_validator = RegexValidator(
    regex=r"^[A-Za-z0-9][A-Za-z0-9._/-]*$",
    message="L’identifiant d’adaptateur contient un caractère interdit.",
)


class AnalysisProfileVersion(models.Model):
    """Version globale et immuable d'un profil d'analyse publié."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Brouillon"
        PUBLISHED = "PUBLISHED", "Publié"
        WITHDRAWN = "WITHDRAWN", "Retiré du catalogue"

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    code = models.CharField(max_length=80, validators=[stable_catalog_identifier])
    version = models.CharField(max_length=40, validators=[stable_catalog_identifier])
    name = models.CharField(max_length=180)
    description = models.TextField(max_length=1200, blank=True)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.DRAFT
    )
    configuration_schema_version = models.CharField(
        max_length=40, validators=[stable_catalog_identifier]
    )
    supported_assemblies = models.JSONField(default=list)
    graph_definition = models.JSONField(default=dict)
    base_configuration = models.JSONField(default=dict)
    analyst_parameter_definitions = models.JSONField(default=list)
    content_sha256 = models.CharField(
        max_length=64, validators=[sha256_validator], blank=True
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_analysis_profiles",
    )
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="published_analysis_profiles",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    published_at = models.DateTimeField(blank=True, null=True)
    withdrawn_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ("code", "version")
        constraints = [
            models.UniqueConstraint(
                fields=("code", "version"),
                name="unique_analysis_profile_code_version",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.version}"

    def save(self, *args, **kwargs) -> None:
        """Interdit toute réécriture du contenu après publication."""
        if self.pk:
            previous = type(self).objects.filter(pk=self.pk).first()
            immutable_fields = (
                "code",
                "version",
                "name",
                "description",
                "configuration_schema_version",
                "supported_assemblies",
                "graph_definition",
                "base_configuration",
                "analyst_parameter_definitions",
                "content_sha256",
                "created_by_id",
                "published_by_id",
                "published_at",
            )
            if (
                previous
                and previous.status != self.Status.DRAFT
                and any(
                    getattr(previous, field) != getattr(self, field)
                    for field in immutable_fields
                )
            ):
                raise ValidationError(
                    "Une version de profil publiée ne peut pas être réécrite."
                )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> tuple[int, dict[str, int]]:
        """Réserve la suppression aux brouillons jamais publiés."""
        if self.status != self.Status.DRAFT:
            raise ValidationError("Une version de profil publiée doit être conservée.")
        return super().delete(*args, **kwargs)


class EngineRelease(models.Model):
    """Release moteur qualifiée par la plateforme, sans chemin d'infrastructure."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Brouillon"
        QUALIFIED = "QUALIFIED", "Qualifiée"
        WITHDRAWN = "WITHDRAWN", "Retirée du catalogue"

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    release_id = models.CharField(
        max_length=100, unique=True, validators=[stable_catalog_identifier]
    )
    package_name = models.CharField(
        max_length=100,
        default="effet-fondateur",
        validators=[stable_catalog_identifier],
    )
    package_version = models.CharField(
        max_length=80, validators=[stable_catalog_identifier]
    )
    source_revision = models.CharField(max_length=64)
    scientific_image_digest = models.CharField(
        max_length=71, validators=[oci_digest_validator]
    )
    configuration_schema_version = models.CharField(
        max_length=40, validators=[stable_catalog_identifier]
    )
    public_schemas_sha256 = models.CharField(
        max_length=64, validators=[sha256_validator]
    )
    adapter_version = models.CharField(
        max_length=80, validators=[adapter_identifier_validator]
    )
    external_tools = models.JSONField(default=dict)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.DRAFT
    )
    content_sha256 = models.CharField(
        max_length=64, validators=[sha256_validator], blank=True
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_engine_releases",
    )
    qualified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="qualified_engine_releases",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    qualified_at = models.DateTimeField(blank=True, null=True)
    withdrawn_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ("-qualified_at", "release_id")

    def __str__(self) -> str:
        return self.release_id

    def save(self, *args, **kwargs) -> None:
        """Interdit toute réécriture d'une release après qualification."""
        if self.pk:
            previous = type(self).objects.filter(pk=self.pk).first()
            immutable_fields = (
                "release_id",
                "package_name",
                "package_version",
                "source_revision",
                "scientific_image_digest",
                "configuration_schema_version",
                "public_schemas_sha256",
                "adapter_version",
                "external_tools",
                "content_sha256",
                "created_by_id",
                "qualified_by_id",
                "qualified_at",
            )
            if (
                previous
                and previous.status != self.Status.DRAFT
                and any(
                    getattr(previous, field) != getattr(self, field)
                    for field in immutable_fields
                )
            ):
                raise ValidationError(
                    "Une release qualifiée ne peut pas être réécrite."
                )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> tuple[int, dict[str, int]]:
        """Réserve la suppression aux releases jamais qualifiées."""
        if self.status != self.Status.DRAFT:
            raise ValidationError("Une release qualifiée doit être conservée.")
        return super().delete(*args, **kwargs)


class ProfileEngineCompatibility(models.Model):
    """Compatibilité publiée entre un profil, une release et un assemblage."""

    profile = models.ForeignKey(
        AnalysisProfileVersion,
        on_delete=models.PROTECT,
        related_name="engine_compatibilities",
    )
    engine_release = models.ForeignKey(
        EngineRelease,
        on_delete=models.PROTECT,
        related_name="profile_compatibilities",
    )
    assembly = models.CharField(max_length=12, choices=Study.Assembly.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("profile__code", "profile__version", "assembly")
        constraints = [
            models.UniqueConstraint(
                fields=("profile", "engine_release", "assembly"),
                name="unique_profile_engine_assembly_compatibility",
            )
        ]

    def clean(self) -> None:
        errors: dict[str, str] = {}
        if self.profile_id:
            if self.profile.status != AnalysisProfileVersion.Status.PUBLISHED:
                errors["profile"] = "Le profil doit être publié."
            if self.assembly not in self.profile.supported_assemblies:
                errors["assembly"] = "Le profil ne déclare pas cet assemblage."
        if self.engine_release_id and (
            self.engine_release.configuration_schema_version
            != self.profile.configuration_schema_version
        ):
            errors["engine_release"] = (
                "La release et le profil doivent partager le même schéma de "
                "configuration."
            )
        if errors:
            raise ValidationError(errors)

    def __str__(self) -> str:
        return f"{self.profile} · {self.engine_release} · {self.assembly}"

    def save(self, *args, **kwargs) -> None:
        """Fige la matrice dès que la release est qualifiée."""
        if self.engine_release.status != EngineRelease.Status.DRAFT:
            raise ValidationError(
                "Les compatibilités d’une release qualifiée sont immuables."
            )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> tuple[int, dict[str, int]]:
        """Empêche la suppression d'une compatibilité déjà empreintée."""
        if self.engine_release.status != EngineRelease.Status.DRAFT:
            raise ValidationError(
                "Les compatibilités d’une release qualifiée sont immuables."
            )
        return super().delete(*args, **kwargs)


class ReferenceAssetVersion(models.Model):
    """Version qualifiée puis publiée d'une référence scientifique externe."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Brouillon"
        QUALIFIED = "QUALIFIED", "Qualifiée"
        PUBLISHED = "PUBLISHED", "Publiée"
        WITHDRAWN = "WITHDRAWN", "Retirée du catalogue"

    class Usage(models.TextChoices):
        GENETIC_MAP = "GENETIC_MAP", "Carte génétique"
        PHASING_PANEL = "PHASING_PANEL", "Panel de phasage"
        ANCESTRY_PANEL = "ANCESTRY_PANEL", "Panel d’ascendance"
        BACKGROUND_PANEL = "BACKGROUND_PANEL", "Panel de comparaison"

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    code = models.CharField(max_length=100, validators=[stable_catalog_identifier])
    version = models.CharField(max_length=80, validators=[stable_catalog_identifier])
    name = models.CharField(max_length=180)
    description = models.TextField(max_length=1200, blank=True)
    usage = models.CharField(max_length=24, choices=Usage.choices)
    assembly = models.CharField(max_length=12, choices=Study.Assembly.choices)
    provider = models.CharField(max_length=120)
    population_scope = models.JSONField(default=list)
    sample_set_version = models.CharField(
        max_length=100, validators=[stable_catalog_identifier]
    )
    sample_count = models.PositiveIntegerField()
    constituent_files = models.JSONField(default=list)
    location_key = models.CharField(
        max_length=160, unique=True, validators=[stable_catalog_identifier]
    )
    license_name = models.CharField(max_length=180)
    terms_summary = models.TextField(max_length=1200)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.DRAFT
    )
    manifest_sha256 = models.CharField(
        max_length=64, validators=[sha256_validator], blank=True
    )
    content_sha256 = models.CharField(
        max_length=64, validators=[sha256_validator], blank=True
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_reference_assets",
    )
    qualified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="qualified_reference_assets",
        blank=True,
        null=True,
    )
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="published_reference_assets",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    qualified_at = models.DateTimeField(blank=True, null=True)
    published_at = models.DateTimeField(blank=True, null=True)
    withdrawn_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ("usage", "code", "version")
        constraints = [
            models.UniqueConstraint(
                fields=("code", "version"),
                name="unique_reference_asset_code_version",
            ),
            models.CheckConstraint(
                condition=Q(sample_count__gte=0),
                name="reference_asset_sample_count_nonnegative",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.version}"

    def save(self, *args, **kwargs) -> None:
        """Fige les métadonnées dès la qualification et le contrat à publication."""
        if self.pk:
            previous = type(self).objects.filter(pk=self.pk).first()
            metadata_fields = (
                "code",
                "version",
                "name",
                "description",
                "usage",
                "assembly",
                "provider",
                "population_scope",
                "sample_set_version",
                "sample_count",
                "constituent_files",
                "location_key",
                "license_name",
                "terms_summary",
                "manifest_sha256",
                "created_by_id",
                "qualified_by_id",
                "qualified_at",
            )
            if (
                previous
                and previous.status != self.Status.DRAFT
                and any(
                    getattr(previous, field) != getattr(self, field)
                    for field in metadata_fields
                )
            ):
                raise ValidationError(
                    "Une référence qualifiée ne peut pas être réécrite."
                )
            publication_fields = ("content_sha256", "published_by_id", "published_at")
            if (
                previous
                and previous.status in {self.Status.PUBLISHED, self.Status.WITHDRAWN}
                and any(
                    getattr(previous, field) != getattr(self, field)
                    for field in publication_fields
                )
            ):
                raise ValidationError(
                    "Une référence publiée ne peut pas être réécrite."
                )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> tuple[int, dict[str, int]]:
        """Réserve la suppression aux brouillons jamais qualifiés."""
        if self.status != self.Status.DRAFT:
            raise ValidationError("Une référence qualifiée doit être conservée.")
        return super().delete(*args, **kwargs)


class ReferenceAssetCompatibility(models.Model):
    """Éligibilité exacte d'une référence pour un triplet profil–release–build."""

    reference_asset = models.ForeignKey(
        ReferenceAssetVersion,
        on_delete=models.PROTECT,
        related_name="compatibilities",
    )
    profile_engine_compatibility = models.ForeignKey(
        ProfileEngineCompatibility,
        on_delete=models.PROTECT,
        related_name="reference_compatibilities",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = (
            "reference_asset__code",
            "profile_engine_compatibility__profile__code",
        )
        constraints = [
            models.UniqueConstraint(
                fields=("reference_asset", "profile_engine_compatibility"),
                name="unique_reference_asset_profile_engine_compatibility",
            )
        ]

    def clean(self) -> None:
        errors: dict[str, str] = {}
        if self.reference_asset_id and (
            self.reference_asset.status != ReferenceAssetVersion.Status.QUALIFIED
        ):
            errors["reference_asset"] = (
                "La référence doit être qualifiée avant de déclarer sa compatibilité."
            )
        if self.profile_engine_compatibility_id:
            compatibility = self.profile_engine_compatibility
            if compatibility.profile.status != AnalysisProfileVersion.Status.PUBLISHED:
                errors["profile_engine_compatibility"] = "Le profil doit être publié."
            elif compatibility.engine_release.status != EngineRelease.Status.QUALIFIED:
                errors["profile_engine_compatibility"] = (
                    "La release moteur doit être qualifiée."
                )
            if (
                self.reference_asset_id
                and compatibility.assembly != self.reference_asset.assembly
            ):
                errors["profile_engine_compatibility"] = (
                    "L’assemblage doit correspondre à celui de la référence."
                )
        if errors:
            raise ValidationError(errors)

    def __str__(self) -> str:
        return f"{self.reference_asset} · {self.profile_engine_compatibility}"

    def save(self, *args, **kwargs) -> None:
        """Autorise l'édition de la matrice seulement avant publication."""
        if self.reference_asset.status != ReferenceAssetVersion.Status.QUALIFIED:
            raise ValidationError(
                "Les compatibilités d’une référence publiée sont immuables."
            )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> tuple[int, dict[str, int]]:
        if self.reference_asset.status != ReferenceAssetVersion.Status.QUALIFIED:
            raise ValidationError(
                "Les compatibilités d’une référence publiée sont immuables."
            )
        return super().delete(*args, **kwargs)


class ResolvedAnalysisPlan(models.Model):
    """Plan tenanté, entièrement résolu puis approuvé sur ses empreintes."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Préparation interne"
        PENDING = "PENDING", "À approuver"
        APPROVED = "APPROVED", "Approuvé"
        REJECTED = "REJECTED", "Refusé"

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="resolved_analysis_plans"
    )
    study = models.ForeignKey(
        Study, on_delete=models.PROTECT, related_name="resolved_analysis_plans"
    )
    snapshot = models.ForeignKey(
        StudySnapshot, on_delete=models.PROTECT, related_name="resolved_analysis_plans"
    )
    profile = models.ForeignKey(
        AnalysisProfileVersion,
        on_delete=models.PROTECT,
        related_name="resolved_analysis_plans",
    )
    engine_release = models.ForeignKey(
        EngineRelease,
        on_delete=models.PROTECT,
        related_name="resolved_analysis_plans",
    )
    assembly = models.CharField(max_length=12, choices=Study.Assembly.choices)
    analyst_options = models.JSONField(default=dict, blank=True)
    resolved_configuration = models.JSONField(default=dict)
    pipeline_yaml = models.TextField()
    reference_manifest = models.JSONField(default=dict)
    references = models.ManyToManyField(
        ReferenceAssetVersion,
        through="ResolvedPlanReference",
        related_name="resolved_analysis_plans",
    )
    registry_sha256 = models.CharField(max_length=64, validators=[sha256_validator])
    assignments_sha256 = models.CharField(max_length=64, validators=[sha256_validator])
    groups_sha256 = models.CharField(max_length=64, validators=[sha256_validator])
    configuration_sha256 = models.CharField(
        max_length=64, validators=[sha256_validator]
    )
    references_sha256 = models.CharField(max_length=64, validators=[sha256_validator])
    content_sha256 = models.CharField(max_length=64, validators=[sha256_validator])
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.DRAFT
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_analysis_plans",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="approved_analysis_plans",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(blank=True, null=True)
    rejected_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=("organization", "status", "created_at"))]

    def __str__(self) -> str:
        return f"{self.study.code} · {str(self.public_id)[:8]}"

    def clean(self) -> None:
        errors: dict[str, str] = {}
        if self.study_id and self.organization_id != self.study.organization_id:
            errors["study"] = "L’étude doit appartenir à l’organisation."
        if self.snapshot_id:
            if self.snapshot.organization_id != self.organization_id:
                errors["snapshot"] = "L’instantané doit appartenir à l’organisation."
            elif self.snapshot.study_id != self.study_id:
                errors["snapshot"] = "L’instantané doit appartenir à l’étude."
            elif self.snapshot.status != StudySnapshot.Status.APPROVED:
                errors["snapshot"] = "L’instantané doit être approuvé."
        if self.study_id and self.assembly != self.study.assembly:
            errors["assembly"] = "L’assemblage doit être celui de l’étude."
        if self.status == self.Status.APPROVED and (
            self.approved_by_id is None or self.approved_at is None
        ):
            errors["status"] = "Un plan approuvé doit tracer son approbation."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs) -> None:
        """Fige tout le contenu dès que le candidat est présenté en revue."""
        if self.pk:
            previous = type(self).objects.filter(pk=self.pk).first()
            immutable_fields = (
                "organization_id",
                "study_id",
                "snapshot_id",
                "profile_id",
                "engine_release_id",
                "assembly",
                "analyst_options",
                "resolved_configuration",
                "pipeline_yaml",
                "reference_manifest",
                "registry_sha256",
                "assignments_sha256",
                "groups_sha256",
                "configuration_sha256",
                "references_sha256",
                "content_sha256",
                "created_by_id",
            )
            if (
                previous
                and previous.status != self.Status.DRAFT
                and any(
                    getattr(previous, field) != getattr(self, field)
                    for field in immutable_fields
                )
            ):
                raise ValidationError("Un plan présenté en revue est immuable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> tuple[int, dict[str, int]]:
        if self.status != self.Status.DRAFT:
            raise ValidationError("Un plan présenté en revue doit être conservé.")
        return super().delete(*args, **kwargs)


class ResolvedPlanReference(models.Model):
    """Épingle une version de référence et son empreinte dans un plan."""

    plan = models.ForeignKey(
        ResolvedAnalysisPlan,
        on_delete=models.CASCADE,
        related_name="reference_links",
    )
    reference_asset = models.ForeignKey(
        ReferenceAssetVersion,
        on_delete=models.PROTECT,
        related_name="plan_links",
    )
    usage = models.CharField(max_length=24, choices=ReferenceAssetVersion.Usage.choices)
    content_sha256 = models.CharField(max_length=64, validators=[sha256_validator])

    class Meta:
        ordering = ("usage", "reference_asset__code")
        constraints = [
            models.UniqueConstraint(
                fields=("plan", "reference_asset"),
                name="unique_reference_asset_per_resolved_plan",
            ),
            models.UniqueConstraint(
                fields=("plan", "usage"),
                name="unique_reference_usage_per_resolved_plan",
            ),
        ]

    def save(self, *args, **kwargs) -> None:
        if self.plan.status != ResolvedAnalysisPlan.Status.DRAFT:
            raise ValidationError("Les références du plan sont immuables.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> tuple[int, dict[str, int]]:
        if self.plan.status != ResolvedAnalysisPlan.Status.DRAFT:
            raise ValidationError("Les références du plan sont immuables.")
        return super().delete(*args, **kwargs)


class PlanApproval(models.Model):
    """Décision humaine immuable portant sur une empreinte exacte du plan."""

    class Kind(models.TextChoices):
        REGISTRY = "REGISTRY", "Registre FID/IID/sample_id"
        ASSIGNMENTS = "ASSIGNMENTS", "Affectations fichier–échantillon"
        GROUPS = "GROUPS", "Groupes et rôles analytiques"
        PLAN = "PLAN", "Plan résolu complet"

    class Verdict(models.TextChoices):
        APPROVED = "APPROVED", "Approuvé"
        REJECTED = "REJECTED", "Refusé"

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    plan = models.ForeignKey(
        ResolvedAnalysisPlan, on_delete=models.PROTECT, related_name="approvals"
    )
    kind = models.CharField(max_length=16, choices=Kind.choices)
    reviewed_sha256 = models.CharField(max_length=64, validators=[sha256_validator])
    verdict = models.CharField(max_length=16, choices=Verdict.choices)
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="analysis_plan_approvals",
    )
    reviewer_role = models.CharField(max_length=16)
    justification = models.TextField(max_length=1200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("plan", "kind"), name="unique_approval_kind_per_plan"
            )
        ]

    def save(self, *args, **kwargs) -> None:
        if self.pk:
            raise ValidationError("Une décision de revue est immuable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> tuple[int, dict[str, int]]:
        raise ValidationError("Une décision de revue doit être conservée.")


class AnalysisRun(models.Model):
    """Intention d'analyse liée à un instantané approuvé et immuable."""

    class Status(models.TextChoices):
        QUEUED = "QUEUED", "En attente"
        RUNNING = "RUNNING", "En cours"
        SUCCEEDED = "SUCCEEDED", "Réussie"
        FAILED = "FAILED", "Échouée"
        BLOCKED = "BLOCKED", "Bloquée"

    class SimulationScenario(models.TextChoices):
        SUCCESS = "SUCCESS", "Succès simulé"
        FAILURE = "FAILURE", "Échec technique puis reprise"
        BLOCKED = "BLOCKED", "Blocage contractuel puis reprise"
        TIMEOUT = "TIMEOUT", "Délai dépassé puis reprise"

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="analysis_runs"
    )
    study = models.ForeignKey(
        Study, on_delete=models.PROTECT, related_name="analysis_runs"
    )
    snapshot = models.ForeignKey(
        StudySnapshot, on_delete=models.PROTECT, related_name="analysis_runs"
    )
    resolved_plan = models.ForeignKey(
        ResolvedAnalysisPlan,
        on_delete=models.PROTECT,
        related_name="analysis_runs",
        blank=True,
        null=True,
    )
    initiated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="initiated_analysis_runs",
    )
    launch_token = models.UUIDField()
    correlation_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.QUEUED
    )
    simulation_scenario = models.CharField(
        max_length=16,
        choices=SimulationScenario.choices,
        default=SimulationScenario.SUCCESS,
    )
    attempt_count = models.PositiveIntegerField(default=0)
    adapter_version = models.CharField(max_length=80, default="simulated-adapter/1")
    engine_package_version = models.CharField(max_length=80, default="simulated")
    engine_git_revision = models.CharField(max_length=64, default="not-executed")
    scientific_image_digest = models.CharField(max_length=160, default="not-executed")
    configuration_sha256 = models.CharField(max_length=64)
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
                fields=("organization", "launch_token"),
                name="unique_analysis_launch_token_per_organization",
            ),
            models.CheckConstraint(
                condition=Q(attempt_count__gte=0),
                name="analysis_attempt_count_nonnegative",
            ),
        ]
        indexes = [
            models.Index(fields=("organization", "status", "queued_at")),
            models.Index(fields=("study", "queued_at")),
        ]

    def clean(self) -> None:
        """Vérifie les frontières de tenant et l'approbation de l'entrée."""
        if self.study_id and self.organization_id != self.study.organization_id:
            raise ValidationError("L’étude doit appartenir à l’organisation du run.")
        if self.snapshot_id:
            if self.organization_id != self.snapshot.organization_id:
                raise ValidationError(
                    "L’instantané doit appartenir à l’organisation du run."
                )
            if self.study_id != self.snapshot.study_id:
                raise ValidationError("L’instantané doit appartenir à l’étude du run.")
            if self.snapshot.status != StudySnapshot.Status.APPROVED:
                raise ValidationError("Seul un instantané approuvé peut être lancé.")
        if self.resolved_plan_id:
            if self.resolved_plan.organization_id != self.organization_id:
                raise ValidationError(
                    "Le plan doit appartenir à l’organisation du run."
                )
            if self.resolved_plan.study_id != self.study_id:
                raise ValidationError("Le plan doit appartenir à l’étude du run.")
            if self.resolved_plan.snapshot_id != self.snapshot_id:
                raise ValidationError("Le run doit utiliser l’instantané de son plan.")
            if self.resolved_plan.status != ResolvedAnalysisPlan.Status.APPROVED:
                raise ValidationError("Seul un plan approuvé peut être lancé.")

    @property
    def can_resume(self) -> bool:
        """Indique si le contrat simulé autorise une nouvelle tentative."""
        return self.status in {self.Status.FAILED, self.Status.BLOCKED}


class AnalysisStep(models.Model):
    """État courant d'une étape stable du protocole simulé."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "En attente"
        RUNNING = "RUNNING", "En cours"
        SUCCEEDED = "SUCCEEDED", "Réussie"
        FAILED = "FAILED", "Échouée"
        BLOCKED = "BLOCKED", "Bloquée"
        NOT_EVALUATED = "NOT_EVALUATED", "Non évaluée"

    analysis_run = models.ForeignKey(
        AnalysisRun, on_delete=models.CASCADE, related_name="steps"
    )
    engine_stage_id = models.CharField(max_length=80)
    position = models.PositiveSmallIntegerField()
    label = models.CharField(max_length=180)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    attempt_count = models.PositiveIntegerField(default=0)
    error_code = models.CharField(max_length=80, blank=True)
    safe_diagnostic = models.TextField(max_length=600, blank=True)
    started_at = models.DateTimeField(blank=True, null=True)
    finished_at = models.DateTimeField(blank=True, null=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("position",)
        constraints = [
            models.UniqueConstraint(
                fields=("analysis_run", "engine_stage_id"),
                name="unique_stage_per_analysis_run",
            ),
            models.UniqueConstraint(
                fields=("analysis_run", "position"),
                name="unique_stage_position_per_analysis_run",
            ),
        ]


class AnalysisAttempt(models.Model):
    """Historique immuable des livraisons réellement commencées par un worker."""

    class Status(models.TextChoices):
        RUNNING = "RUNNING", "En cours"
        SUCCEEDED = "SUCCEEDED", "Réussie"
        FAILED = "FAILED", "Échouée"
        BLOCKED = "BLOCKED", "Bloquée"

    analysis_run = models.ForeignKey(
        AnalysisRun, on_delete=models.CASCADE, related_name="attempts"
    )
    number = models.PositiveIntegerField()
    status = models.CharField(max_length=16, choices=Status.choices)
    worker_delivery_id = models.UUIDField(unique=True)
    error_code = models.CharField(max_length=80, blank=True)
    safe_diagnostic = models.TextField(max_length=600, blank=True)
    started_at = models.DateTimeField()
    finished_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ("number",)
        constraints = [
            models.UniqueConstraint(
                fields=("analysis_run", "number"),
                name="unique_attempt_number_per_analysis_run",
            )
        ]


class AnalysisTask(models.Model):
    """Message durable minimal, visible par le worker après commit seulement."""

    class Status(models.TextChoices):
        READY = "READY", "Prête"
        LEASED = "LEASED", "Réservée"
        COMPLETED = "COMPLETED", "Traitée"

    analysis_run = models.OneToOneField(
        AnalysisRun, on_delete=models.CASCADE, related_name="task"
    )
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.READY
    )
    available_at = models.DateTimeField()
    lease_token = models.UUIDField(blank=True, null=True)
    lease_expires_at = models.DateTimeField(blank=True, null=True)
    delivery_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("created_at",)
        indexes = [models.Index(fields=("status", "available_at"))]
