"""Administration des seules métadonnées des preuves."""

from django.contrib import admin

from .models import (
    IndividualSource,
    SampleSourceAssignment,
    SourceFile,
    SourceQualificationEvent,
    TargetGenotypeEvidence,
)

admin.site.register(SourceFile)
admin.site.register(IndividualSource)
admin.site.register(SampleSourceAssignment)
admin.site.register(SourceQualificationEvent)
admin.site.register(TargetGenotypeEvidence)
