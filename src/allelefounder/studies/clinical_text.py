"""Bornes éditoriales du résumé clinique destiné au rapport."""

CLINICAL_DESCRIPTION_MIN_WORDS = 1_000
CLINICAL_DESCRIPTION_MAX_WORDS = 3_000
CLINICAL_DESCRIPTION_MAX_CHARACTERS = 30_000


def clinical_description_word_count(value: str) -> int:
    """Compte les mots séparés par des espaces après normalisation."""
    return len(value.split())
