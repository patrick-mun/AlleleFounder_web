import re

from django.db import migrations


PMCID_PATTERN = re.compile(r"\bPMC\d+\b", re.IGNORECASE)
CITATION_BLOCK_PATTERN = re.compile(
    r"[\[(]\s*(?P<pmcids>(?:PMCID\s*:\s*)?PMC\d+"
    r"(?:\s*[,;]\s*(?:PMCID\s*:\s*)?PMC\d+)*)\s*[\])]",
    re.IGNORECASE,
)


def number_description(description: str) -> tuple[str, list[str]]:
    citation_order: list[str] = []

    def replace_citation(match: re.Match[str]) -> str:
        numbers: list[int] = []
        for pmcid in PMCID_PATTERN.findall(match.group("pmcids").upper()):
            if pmcid not in citation_order:
                citation_order.append(pmcid)
            citation_number = citation_order.index(pmcid) + 1
            if citation_number not in numbers:
                numbers.append(citation_number)
        return f"[{','.join(str(number) for number in numbers)}]"

    return CITATION_BLOCK_PATTERN.sub(replace_citation, description), citation_order


def number_draft_citations(apps, schema_editor) -> None:
    """Normalise les anciens marqueurs des seuls brouillons modifiables."""
    context_model = apps.get_model("studies", "StudyClinicalContext")
    reference_model = apps.get_model("studies", "StudyBibliographyReference")

    contexts = context_model.objects.filter(
        status="DRAFT",
        clinical_description__icontains="PMC",
    )
    for context in contexts.iterator():
        allowed_pmcids = set(
            reference_model.objects.filter(
                clinical_context_id=context.pk,
                is_selected=True,
                is_dismissed=False,
                verification_status="VERIFIED",
                access_status="OPEN",
                publication_status__in=("CURRENT", "CORRECTED"),
            ).values_list("pmcid", flat=True)
        )
        source_pmcids = {
            pmcid.upper()
            for pmcid in PMCID_PATTERN.findall(context.clinical_description)
        }
        if not source_pmcids or not source_pmcids <= allowed_pmcids:
            continue

        description, citation_order = number_description(context.clinical_description)
        if not citation_order or PMCID_PATTERN.search(description):
            continue
        context.clinical_description = description
        context.synthesis_citation_order = citation_order
        context.save(update_fields=("clinical_description", "synthesis_citation_order"))


class Migration(migrations.Migration):
    dependencies = [
        ("studies", "0014_studyclinicalcontext_synthesis_citation_order"),
    ]

    operations = [
        migrations.RunPython(number_draft_citations, migrations.RunPython.noop),
    ]
