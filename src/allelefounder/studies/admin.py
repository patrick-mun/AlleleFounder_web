"""Administration technique des brouillons d'étude."""

from django.contrib import admin

from .models import (
    AnalyticalGroup,
    BiologicalSample,
    Family,
    GroupMembership,
    Individual,
    SampleExternalIdentifier,
    Study,
    StudyRevisionEvent,
    TargetVariant,
)


@admin.register(Study)
class StudyAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "organization", "status", "revision")
    list_filter = ("status", "assembly", "organization")
    search_fields = ("code", "name")
    readonly_fields = ("public_id", "revision", "created_at", "updated_at")


admin.site.register(TargetVariant)
admin.site.register(Family)
admin.site.register(Individual)
admin.site.register(BiologicalSample)
admin.site.register(SampleExternalIdentifier)
admin.site.register(AnalyticalGroup)
admin.site.register(GroupMembership)
admin.site.register(StudyRevisionEvent)
