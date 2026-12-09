"""Administration technique en lecture de l'état des analyses."""

from django.contrib import admin, messages

from .catalog import (
    CatalogValidationError,
    publish_analysis_profile,
    publish_reference_asset,
    qualify_engine_release,
    qualify_reference_asset,
    withdraw_analysis_profile,
    withdraw_engine_release,
    withdraw_reference_asset,
)
from .models import (
    AnalysisAttempt,
    AnalysisProfileVersion,
    AnalysisRun,
    AnalysisStep,
    AnalysisTask,
    EngineRelease,
    ProfileEngineCompatibility,
    ReferenceAssetCompatibility,
    ReferenceAssetVersion,
)


@admin.register(AnalysisProfileVersion)
class AnalysisProfileVersionAdmin(admin.ModelAdmin):
    list_display = ("code", "version", "status", "published_at")
    list_filter = ("status", "configuration_schema_version")
    search_fields = ("code", "version", "name", "content_sha256")
    readonly_fields = (
        "public_id",
        "content_sha256",
        "published_by",
        "published_at",
        "withdrawn_at",
        "created_at",
    )
    actions = ("publish_selected", "withdraw_selected")

    def has_delete_permission(self, request, obj=None) -> bool:
        return obj is not None and obj.status == AnalysisProfileVersion.Status.DRAFT

    def get_readonly_fields(self, request, obj=None):
        fields = self.readonly_fields
        if obj is not None and obj.status != AnalysisProfileVersion.Status.DRAFT:
            fields += (
                "code",
                "version",
                "name",
                "description",
                "configuration_schema_version",
                "supported_assemblies",
                "graph_definition",
                "base_configuration",
                "analyst_parameter_definitions",
                "created_by",
            )
        return fields

    @admin.action(description="Publier les profils sélectionnés")
    def publish_selected(self, request, queryset) -> None:
        self._apply_action(request, queryset, publish_analysis_profile)

    @admin.action(description="Retirer les profils sélectionnés")
    def withdraw_selected(self, request, queryset) -> None:
        self._apply_action(request, queryset, withdraw_analysis_profile)

    def _apply_action(self, request, queryset, service) -> None:
        succeeded = 0
        for profile in queryset:
            try:
                service(profile=profile, actor=request.user)
            except CatalogValidationError as error:
                self.message_user(request, str(error), level=messages.ERROR)
            else:
                succeeded += 1
        if succeeded:
            self.message_user(request, f"{succeeded} profil(s) mis à jour.")


class ProfileEngineCompatibilityInline(admin.TabularInline):
    model = ProfileEngineCompatibility
    extra = 0


@admin.register(EngineRelease)
class EngineReleaseAdmin(admin.ModelAdmin):
    list_display = ("release_id", "package_version", "status", "qualified_at")
    list_filter = ("status", "configuration_schema_version")
    search_fields = ("release_id", "package_version", "source_revision")
    readonly_fields = (
        "public_id",
        "content_sha256",
        "qualified_by",
        "qualified_at",
        "withdrawn_at",
        "created_at",
    )
    inlines = (ProfileEngineCompatibilityInline,)
    actions = ("qualify_selected", "withdraw_selected")

    def has_delete_permission(self, request, obj=None) -> bool:
        return obj is not None and obj.status == EngineRelease.Status.DRAFT

    def get_readonly_fields(self, request, obj=None):
        fields = self.readonly_fields
        if obj is not None and obj.status != EngineRelease.Status.DRAFT:
            fields += (
                "release_id",
                "package_name",
                "package_version",
                "source_revision",
                "scientific_image_digest",
                "configuration_schema_version",
                "public_schemas_sha256",
                "adapter_version",
                "external_tools",
                "created_by",
            )
        return fields

    def get_inline_instances(self, request, obj=None):
        if obj is not None and obj.status != EngineRelease.Status.DRAFT:
            return []
        return super().get_inline_instances(request, obj)

    @admin.action(description="Qualifier les releases sélectionnées")
    def qualify_selected(self, request, queryset) -> None:
        self._apply_action(request, queryset, qualify_engine_release)

    @admin.action(description="Retirer les releases sélectionnées")
    def withdraw_selected(self, request, queryset) -> None:
        self._apply_action(request, queryset, withdraw_engine_release)

    def _apply_action(self, request, queryset, service) -> None:
        succeeded = 0
        for engine_release in queryset:
            try:
                service(engine_release=engine_release, actor=request.user)
            except CatalogValidationError as error:
                self.message_user(request, str(error), level=messages.ERROR)
            else:
                succeeded += 1
        if succeeded:
            self.message_user(request, f"{succeeded} release(s) mise(s) à jour.")


class ReferenceAssetCompatibilityInline(admin.TabularInline):
    model = ReferenceAssetCompatibility
    extra = 0


@admin.register(ReferenceAssetVersion)
class ReferenceAssetVersionAdmin(admin.ModelAdmin):
    list_display = ("code", "version", "usage", "assembly", "status")
    list_filter = ("status", "usage", "assembly")
    search_fields = ("code", "version", "name", "provider", "content_sha256")
    readonly_fields = (
        "public_id",
        "manifest_sha256",
        "content_sha256",
        "qualified_by",
        "qualified_at",
        "published_by",
        "published_at",
        "withdrawn_at",
        "created_at",
    )
    inlines = (ReferenceAssetCompatibilityInline,)
    actions = ("qualify_selected", "publish_selected", "withdraw_selected")

    def has_delete_permission(self, request, obj=None) -> bool:
        return obj is not None and obj.status == ReferenceAssetVersion.Status.DRAFT

    def get_readonly_fields(self, request, obj=None):
        fields = self.readonly_fields
        if obj is not None and obj.status != ReferenceAssetVersion.Status.DRAFT:
            fields += (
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
                "created_by",
            )
        return fields

    def get_inline_instances(self, request, obj=None):
        if obj is None or obj.status != ReferenceAssetVersion.Status.QUALIFIED:
            return []
        return super().get_inline_instances(request, obj)

    @admin.action(description="Qualifier les références sélectionnées")
    def qualify_selected(self, request, queryset) -> None:
        self._apply_action(request, queryset, qualify_reference_asset)

    @admin.action(description="Publier les références sélectionnées")
    def publish_selected(self, request, queryset) -> None:
        self._apply_action(request, queryset, publish_reference_asset)

    @admin.action(description="Retirer les références sélectionnées")
    def withdraw_selected(self, request, queryset) -> None:
        self._apply_action(request, queryset, withdraw_reference_asset)

    def _apply_action(self, request, queryset, service) -> None:
        succeeded = 0
        for reference_asset in queryset:
            try:
                service(reference_asset=reference_asset, actor=request.user)
            except CatalogValidationError as error:
                self.message_user(request, str(error), level=messages.ERROR)
            else:
                succeeded += 1
        if succeeded:
            self.message_user(request, f"{succeeded} référence(s) mise(s) à jour.")


@admin.register(AnalysisRun)
class AnalysisRunAdmin(admin.ModelAdmin):
    list_display = ("public_id", "study", "status", "attempt_count", "queued_at")
    list_filter = ("status", "simulation_scenario")
    search_fields = ("public_id", "study__code")
    readonly_fields = ("public_id", "correlation_id", "queued_at", "updated_at")


admin.site.register(AnalysisStep)
admin.site.register(AnalysisAttempt)
admin.site.register(AnalysisTask)
