"""Administration des seules métadonnées des preuves."""

from django.contrib import admin

from .models import IndividualSource, SourceFile, TargetGenotypeEvidence

admin.site.register(SourceFile)
admin.site.register(IndividualSource)
admin.site.register(TargetGenotypeEvidence)
