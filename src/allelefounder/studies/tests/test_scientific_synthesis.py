"""Tests du travail préparatoire de la synthèse scientifique."""

from __future__ import annotations

import json
from io import BytesIO
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from allelefounder.studies.openai_clinical import OpenAIClinicalError
from allelefounder.studies.pmc_full_text import fetch_pmc_full_text
from allelefounder.studies.scientific_synthesis import (
    ArticleDocument,
    EvidenceCard,
    comparative_tables,
    extract_evidence_card,
    generate_clinical_explanation,
    generate_clinical_revision,
    generate_scientific_synthesis,
)


def _openai_response(result: dict[str, object]) -> BytesIO:
    return BytesIO(
        json.dumps(
            {
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {"type": "output_text", "text": json.dumps(result)}
                        ],
                    }
                ]
            }
        ).encode()
    )


def _evidence_card(pmcid: str, *, role: str = "CORE_TARGET") -> EvidenceCard:
    return EvidenceCard(
        pmcid=pmcid,
        role=role,
        input_scope="FULL_TEXT",
        study_type="Série de cas",
        population="Trois cas synthétiques",
        phenotypes=("Phénotype A",),
        genetics=("Variant du gène GENE1",),
        inheritance="Autosomique récessive",
        methods=("Séquençage",),
        key_results=("Association observée",),
        mechanisms=("Mécanisme proposé",),
        limitations=("Petit effectif",),
        evidence_locations=("Résultats",),
    )


class PMCFullTextTests(SimpleTestCase):
    @override_settings(PMC_FULL_TEXT_TIMEOUT_SECONDS=3)
    @patch("allelefounder.studies.pmc_full_text.urlopen")
    def test_reads_scientific_sections_and_excludes_references(
        self, mocked_urlopen
    ) -> None:
        mocked_urlopen.return_value = BytesIO(
            json.dumps(
                [
                    {
                        "infons": {"license": "CC BY"},
                        "documents": [
                            {
                                "id": "PMC1234567",
                                "infons": {},
                                "passages": [
                                    {
                                        "infons": {"section": "Methods"},
                                        "text": "Synthetic cohort and methods.",
                                    },
                                    {
                                        "infons": {"section": "Results"},
                                        "text": "Synthetic scientific result.",
                                    },
                                    {
                                        "infons": {"section": "References"},
                                        "text": "Reference list must not be sent.",
                                    },
                                ],
                            }
                        ],
                    }
                ]
            ).encode()
        )

        full_text = fetch_pmc_full_text("PMC1234567")

        request = mocked_urlopen.call_args.args[0]
        self.assertIn("BioC_json/PMC1234567/unicode", request.full_url)
        self.assertEqual(full_text.license_name, "CC BY")
        self.assertEqual(
            [section.name for section in full_text.sections], ["Methods", "Results"]
        )
        self.assertNotIn("Reference list", str(full_text.sections))
        self.assertEqual(len(full_text.content_sha256), 64)


class ScientificSynthesisTests(SimpleTestCase):
    @override_settings(OPENAI_CLINICAL_MODEL="gpt-synthetic")
    @patch("allelefounder.studies.scientific_synthesis.urlopen")
    def test_clinical_explanation_defines_a_scientific_term(
        self, mocked_urlopen
    ) -> None:
        mocked_urlopen.return_value = _openai_response(
            {
                "can_explain": True,
                "explanation_text": (
                    "L’épissage est une étape de maturation de l’ARN au cours "
                    "de laquelle certaines séquences sont retirées."
                ),
                "scope_note": "Définition générale, sans interprétation individuelle.",
            }
        )

        explanation = generate_clinical_explanation(
            api_key="sk-synthetic",
            project_id="",
            source_excerpt="épissage",
            instruction="Que signifie ce terme ?",
        )

        body = json.loads(mocked_urlopen.call_args.args[0].data)
        self.assertEqual(body["text"]["format"]["name"], "clinical_excerpt_explanation")
        self.assertIn("maturation de l’ARN", explanation.explanation_text)
        self.assertIn("sans interprétation", explanation.scope_note)

    @override_settings(OPENAI_CLINICAL_MODEL="gpt-synthetic")
    @patch("allelefounder.studies.scientific_synthesis.urlopen")
    def test_local_revision_preserves_numeric_citations(self, mocked_urlopen) -> None:
        mocked_urlopen.return_value = _openai_response(
            {
                "can_revise": True,
                "revised_text": "Une formulation scientifique plus concise [1,2].",
                "change_summary": "La formulation a été allégée.",
            }
        )

        revision = generate_clinical_revision(
            api_key="sk-synthetic",
            project_id="",
            source_excerpt="Une formulation scientifique trop longue [1, 2].",
            instruction="Rendre la phrase plus concise.",
        )

        body = json.loads(mocked_urlopen.call_args.args[0].data)
        self.assertFalse(body["store"])
        self.assertEqual(body["text"]["format"]["name"], "clinical_excerpt_revision")
        self.assertEqual(
            revision.revised_text,
            "Une formulation scientifique plus concise [1,2].",
        )

    @patch("allelefounder.studies.scientific_synthesis.urlopen")
    def test_local_revision_rejects_a_modified_citation(self, mocked_urlopen) -> None:
        mocked_urlopen.return_value = _openai_response(
            {
                "can_revise": True,
                "revised_text": "Texte corrigé [2].",
                "change_summary": "Correction.",
            }
        )

        with self.assertRaisesRegex(OpenAIClinicalError, "modifié les citations"):
            generate_clinical_revision(
                api_key="sk-synthetic",
                project_id="",
                source_excerpt="Texte source [1].",
                instruction="Corriger.",
            )

    @override_settings(OPENAI_CLINICAL_MODEL="gpt-synthetic")
    @patch("allelefounder.studies.scientific_synthesis.urlopen")
    def test_evidence_extraction_receives_full_text_and_declares_its_scope(
        self, mocked_urlopen
    ) -> None:
        mocked_urlopen.return_value = _openai_response(
            {
                **_evidence_card("PMC1234567").as_dict(),
                "input_scope": "FULL_TEXT",
            }
        )

        card = extract_evidence_card(
            api_key="sk-synthetic",
            project_id="proj_synthetic",
            syndrome_name="Syndrome synthétique",
            gene_symbol="GENE1",
            document=ArticleDocument(
                pmcid="PMC1234567",
                title="Article synthétique",
                abstract="Résumé synthétique.",
                input_scope="FULL_TEXT",
                sections=(
                    {"name": "Methods", "text": "Méthode synthétique."},
                    {"name": "Results", "text": "Résultat synthétique."},
                ),
            ),
        )

        request = mocked_urlopen.call_args.args[0]
        body = json.loads(request.data)
        self.assertFalse(body["store"])
        self.assertTrue(body["text"]["format"]["strict"])
        self.assertIn("Résultat synthétique", body["input"][1]["content"])
        self.assertEqual(card.input_scope, "FULL_TEXT")
        self.assertEqual(card.role, "CORE_TARGET")

    @override_settings(OPENAI_CLINICAL_MODEL="gpt-synthetic")
    @patch("allelefounder.studies.scientific_synthesis.urlopen")
    def test_synthesis_prompt_requires_topic_first_comparison(
        self, mocked_urlopen
    ) -> None:
        mocked_urlopen.return_value = _openai_response(
            {
                "clinical_description": " ".join(
                    f"mot{index}" for index in range(1_000)
                )
                + " [PMC1234567].",
                "outline": ["Périmètre", "Phénotype", "Limites"],
                "source_claims": [
                    {"pmcid": "PMC1234567", "claim": "Résultat synthétique."}
                ],
            }
        )

        synthesis = generate_scientific_synthesis(
            api_key="sk-synthetic",
            project_id="",
            syndrome_name="Syndrome synthétique",
            gene_symbol="GENE1",
            phenotype_terms="Phénotype A",
            cards=(
                _evidence_card("PMC1234567"),
                _evidence_card("PMC7654321", role="COMPARATOR"),
            ),
        )

        body = json.loads(mocked_urlopen.call_args.args[0].data)
        instructions = body["input"][0]["content"]
        self.assertIn("par thèmes", instructions)
        self.assertIn("jamais comme une succession", instructions)
        self.assertIn("Compare explicitement", instructions)
        self.assertEqual(synthesis.outline[0], "Périmètre")
        self.assertIn("[1]", synthesis.description)
        self.assertNotIn("PMC1234567", synthesis.description)
        self.assertEqual(synthesis.citation_order, ("PMC1234567",))

    @override_settings(OPENAI_CLINICAL_MODEL="gpt-synthetic")
    @patch("allelefounder.studies.scientific_synthesis.urlopen")
    def test_synthesis_numbers_sources_by_first_appearance(
        self, mocked_urlopen
    ) -> None:
        mocked_urlopen.return_value = _openai_response(
            {
                "clinical_description": " ".join(
                    f"mot{index}" for index in range(1_000)
                )
                + " [PMC7654321]. Convergence [PMC1234567,PMC7654321].",
                "outline": ["Périmètre", "Résultats", "Limites"],
                "source_claims": [
                    {"pmcid": "PMC7654321", "claim": "Premier résultat."},
                    {"pmcid": "PMC1234567", "claim": "Second résultat."},
                ],
            }
        )

        synthesis = generate_scientific_synthesis(
            api_key="sk-synthetic",
            project_id="",
            syndrome_name="Syndrome synthétique",
            gene_symbol="GENE1",
            phenotype_terms="Phénotype A",
            cards=(
                _evidence_card("PMC1234567"),
                _evidence_card("PMC7654321", role="COMPARATOR"),
            ),
        )

        self.assertIn("[1]", synthesis.description)
        self.assertIn("[2,1]", synthesis.description)
        self.assertNotIn("PMC", synthesis.description)
        self.assertEqual(
            synthesis.citation_order,
            ("PMC7654321", "PMC1234567"),
        )

    @override_settings(OPENAI_CLINICAL_MODEL="gpt-synthetic")
    @patch("allelefounder.studies.scientific_synthesis.urlopen")
    def test_synthesis_normalizes_legacy_pmcid_labels(self, mocked_urlopen) -> None:
        mocked_urlopen.return_value = _openai_response(
            {
                "clinical_description": " ".join(
                    f"mot{index}" for index in range(1_000)
                )
                + " (PMCID: PMC7654321; PMCID: PMC1234567).",
                "outline": ["Périmètre", "Résultats", "Limites"],
                "source_claims": [
                    {"pmcid": "PMC7654321", "claim": "Premier résultat."},
                    {"pmcid": "PMC1234567", "claim": "Second résultat."},
                ],
            }
        )

        synthesis = generate_scientific_synthesis(
            api_key="sk-synthetic",
            project_id="",
            syndrome_name="Syndrome synthétique",
            gene_symbol="GENE1",
            phenotype_terms="Phénotype A",
            cards=(
                _evidence_card("PMC1234567"),
                _evidence_card("PMC7654321", role="COMPARATOR"),
            ),
        )

        self.assertIn("[1,2]", synthesis.description)
        self.assertNotIn("PMCID", synthesis.description)
        self.assertEqual(
            synthesis.citation_order,
            ("PMC7654321", "PMC1234567"),
        )

    def test_comparative_table_uses_the_same_fields_for_each_article(self) -> None:
        tables = comparative_tables(
            (
                _evidence_card("PMC1234567"),
                _evidence_card("PMC7654321", role="COMPARATOR"),
            )
        )

        self.assertEqual(len(tables), 1)
        self.assertEqual(len(tables[0]["rows"]), 2)
        self.assertEqual(tables[0]["rows"][1][0], "PMC7654321")
        self.assertIn("Données génétiques et transmission", tables[0]["columns"])
