"""Administration technique en lecture de l'état des analyses."""

from django.contrib import admin

from .models import AnalysisAttempt, AnalysisRun, AnalysisStep, AnalysisTask


@admin.register(AnalysisRun)
class AnalysisRunAdmin(admin.ModelAdmin):
    list_display = ("public_id", "study", "status", "attempt_count", "queued_at")
    list_filter = ("status", "simulation_scenario")
    search_fields = ("public_id", "study__code")
    readonly_fields = ("public_id", "correlation_id", "queued_at", "updated_at")


admin.site.register(AnalysisStep)
admin.site.register(AnalysisAttempt)
admin.site.register(AnalysisTask)
