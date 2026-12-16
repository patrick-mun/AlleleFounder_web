"""Tests de la file documentaire et de ses adaptateurs externes simulés."""

from __future__ import annotations

import json
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError

from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone

from allelefounder.accounts.ai_credentials import encrypt_api_key
from allelefounder.accounts.models import (
    Organization,
    PersonalOpenAICredential,
    User,
)
from allelefounder.studies.bibliography_publications import (
    SOURCE_EUROPE_PMC,
    SOURCE_PUBMED,
    OpenAccessPublication,
    publication_matches_clinical_target,
    publication_matches_syndrome,
)
from allelefounder.studies.bibliography_search import (
    BibliographySearchResult,
    search_bibliography_sources,
)
from allelefounder.studies.clinical_research import (
    apply_clinical_revision,
    claim_next_clinical_research_task,
    execute_claimed_clinical_research_task,
    queue_clinical_research_task,
    queue_clinical_revision,
)
from allelefounder.studies.europe_pmc import EuropePMCError
from allelefounder.studies.europe_pmc import (
    search_open_access_publications as search_europe_pmc,
)
from allelefounder.studies.models import (
    ClinicalResearchTask,
    ClinicalRevisionProposal,
    Study,
    StudyBibliographyReference,
    StudyClinicalContext,
)
from allelefounder.studies.openai_clinical import (
    OpenAIClinicalError,
    SourceExcerpt,
    generate_clinical_draft,
)
from allelefounder.studies.pubmed import (
    search_open_access_publications as search_pubmed,
)


def _synthetic_clinical_description(word_count: int = 1_000) -> str:
    return " ".join(f"mot{index}" for index in range(word_count))


class ClinicalResearchAdapterTests(TestCase):
    @override_settings(EUROPE_PMC_PAGE_SIZE=5, EUROPE_PMC_TIMEOUT_SECONDS=3)
    @patch("allelefounder.studies.europe_pmc.urlopen")
    def test_europe_pmc_uses_a_fixed_open_access_query(self, mocked_urlopen) -> None:
        mocked_urlopen.return_value = BytesIO(
            json.dumps(
                {
                    "resultList": {
                        "result": [
                            {
                                "pmid": "12345678",
                                "pmcid": "PMC1234567",
                                "doi": "10.1/synthetic",
                                "title": (
                                    "Adams-Oliver syndrome associated with DOCK6"
                                ),
                                "authorString": "Martin et al.",
                                "pubYear": "2026",
                                "abstractText": (
                                    "Résumé public synthétique sur le syndrome."
                                ),
                                "isOpenAccess": "Y",
                            }
                        ]
                    }
                }
            ).encode()
        )

        publications = search_europe_pmc(
            syndrome_name="Syndrome Adams Oliver",
            gene_symbol="GENE1",
        )

        request = mocked_urlopen.call_args.args[0]
        self.assertTrue(
            request.full_url.startswith(
                "https://www.ebi.ac.uk/europepmc/webservices/rest/search?"
            )
        )
        self.assertIn("OPEN_ACCESS", request.full_url)
        self.assertIn("adams+oliver", request.full_url.lower())
        self.assertIn("GENE_PROTEIN", request.full_url)
        self.assertNotIn("participant", request.full_url.lower())
        self.assertEqual(publications[0].pmcid, "PMC1234567")
        self.assertEqual(
            publications[0].full_text_url,
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC1234567/",
        )

    @patch("allelefounder.studies.europe_pmc.urlopen")
    def test_europe_pmc_tolerates_a_minor_syndrome_spelling_variant(
        self, mocked_urlopen
    ) -> None:
        mocked_urlopen.return_value = BytesIO(
            json.dumps(
                {
                    "resultList": {
                        "result": [
                            {
                                "pmid": "12345678",
                                "pmcid": "PMC1234567",
                                "title": ("DOCK6 variants in Adams-Oliver syndrome"),
                                "authorString": "Martin et al.",
                                "pubYear": "2026",
                                "abstractText": "Résumé public.",
                                "isOpenAccess": "Y",
                            }
                        ]
                    }
                }
            ).encode()
        )

        publications = search_europe_pmc(
            syndrome_name="Syndrome Adams Olivier",
            gene_symbol="DOCK6",
        )

        self.assertEqual(len(publications), 1)

    @override_settings(EUROPE_PMC_PAGE_SIZE=5, EUROPE_PMC_TIMEOUT_SECONDS=3)
    @patch("allelefounder.studies.europe_pmc.urlopen")
    def test_europe_pmc_searches_with_a_gene_only(self, mocked_urlopen) -> None:
        mocked_urlopen.return_value = BytesIO(
            json.dumps(
                {
                    "resultList": {
                        "result": [
                            {
                                "pmid": "12345678",
                                "pmcid": "PMC1234567",
                                "title": "DOCK6 variants in a congenital disorder",
                                "authorString": "Martin et al.",
                                "pubYear": "2026",
                                "abstractText": "A public report about DOCK6.",
                                "isOpenAccess": "Y",
                            }
                        ]
                    }
                }
            ).encode()
        )

        publications = search_europe_pmc(syndrome_name="", gene_symbol="DOCK6")

        request = mocked_urlopen.call_args.args[0]
        self.assertIn("GENE_PROTEIN", request.full_url)
        self.assertNotIn("TITLE_ABS%3A%22%22", request.full_url)
        self.assertEqual(len(publications), 1)

    def test_syndrome_filter_does_not_require_subtype_words_in_every_article(
        self,
    ) -> None:
        publication = OpenAccessPublication(
            pmid="12345678",
            pmcid="PMC1234567",
            doi="10.1/synthetic",
            title="DOCK6 variants in Adams-Oliver syndrome",
            authors="Martin et al.",
            publication_year=2026,
            abstract="Open report about Adams-Oliver syndrome.",
            is_retracted=False,
        )

        self.assertTrue(
            publication_matches_syndrome(
                publication,
                syndrome_name="Adams Oliver type 2",
            )
        )
        self.assertFalse(
            publication_matches_syndrome(
                publication,
                syndrome_name="Syndrome de démonstration type 2",
            )
        )

    def test_clinical_target_filter_accepts_each_identity_independently(self) -> None:
        publication = OpenAccessPublication(
            pmid="12345678",
            pmcid="PMC1234567",
            doi="10.1/synthetic",
            title="DOCK6 variants in Adams-Oliver syndrome",
            authors="Martin et al.",
            publication_year=2026,
            abstract="Open report about the syndrome.",
            is_retracted=False,
        )

        self.assertTrue(
            publication_matches_clinical_target(
                publication,
                syndrome_name="Adams Oliver",
                gene_symbol="",
            )
        )
        self.assertTrue(
            publication_matches_clinical_target(
                publication,
                syndrome_name="",
                gene_symbol="DOCK6",
            )
        )
        self.assertFalse(
            publication_matches_clinical_target(
                publication,
                syndrome_name="",
                gene_symbol="GENE1",
            )
        )

    @override_settings(
        PUBMED_PAGE_SIZE=5,
        PUBMED_TIMEOUT_SECONDS=3,
        PUBMED_TOOL="AlleleFounderTest",
        PUBMED_CONTACT_EMAIL="maintainer@example.test",
    )
    @patch("allelefounder.studies.pubmed.urlopen")
    def test_pubmed_searches_and_fetches_verified_pmc_records(
        self,
        mocked_urlopen,
    ) -> None:
        search_payload = json.dumps(
            {"esearchresult": {"idlist": ["12345678"]}}
        ).encode()
        fetch_payload = b"""<?xml version="1.0" encoding="UTF-8"?>
        <PubmedArticleSet>
          <PubmedArticle>
            <MedlineCitation>
              <PMID>12345678</PMID>
              <Article>
                <Journal><JournalIssue><PubDate><Year>2026</Year></PubDate></JournalIssue></Journal>
                <ArticleTitle>DOCK6 variants in Adams-Oliver syndrome</ArticleTitle>
                <Abstract>
                  <AbstractText>Public abstract about the syndrome.</AbstractText>
                </Abstract>
                <AuthorList>
                  <Author><LastName>Martin</LastName><Initials>AB</Initials></Author>
                </AuthorList>
                <PublicationTypeList>
                  <PublicationType>Journal Article</PublicationType>
                </PublicationTypeList>
              </Article>
            </MedlineCitation>
            <PubmedData><ArticleIdList>
              <ArticleId IdType="pubmed">12345678</ArticleId>
              <ArticleId IdType="pmc">PMC1234567</ArticleId>
              <ArticleId IdType="doi">10.1/synthetic</ArticleId>
            </ArticleIdList></PubmedData>
          </PubmedArticle>
        </PubmedArticleSet>"""
        mocked_urlopen.side_effect = [BytesIO(search_payload), BytesIO(fetch_payload)]

        publications = search_pubmed(
            syndrome_name="Syndrome Adams Olivier",
            gene_symbol="DOCK6",
        )

        search_request = mocked_urlopen.call_args_list[0].args[0]
        fetch_request = mocked_urlopen.call_args_list[1].args[0]
        self.assertIn("esearch.fcgi", search_request.full_url)
        self.assertIn("free+full+text", search_request.full_url)
        self.assertIn("adams+olivier", search_request.full_url.lower())
        self.assertIn("AlleleFounderTest", search_request.full_url)
        self.assertIn("maintainer%40example.test", search_request.full_url)
        self.assertIn("efetch.fcgi", fetch_request.full_url)
        self.assertEqual(publications[0].pmcid, "PMC1234567")
        self.assertEqual(publications[0].discovery_sources, (SOURCE_PUBMED,))

    @override_settings(
        PUBMED_PAGE_SIZE=5,
        PUBMED_TIMEOUT_SECONDS=3,
        PUBMED_TOOL="AlleleFounderTest",
        PUBMED_CONTACT_EMAIL="",
    )
    @patch("allelefounder.studies.pubmed._request_bytes")
    def test_pubmed_searches_with_a_syndrome_only(self, mocked_request) -> None:
        mocked_request.return_value = json.dumps(
            {"esearchresult": {"idlist": []}}
        ).encode()

        publications = search_pubmed(
            syndrome_name="Syndrome Adams Oliver",
            gene_symbol="",
        )

        parameters = mocked_request.call_args.args[1]
        self.assertIn('"adams oliver"[Title/Abstract]', parameters["term"])
        self.assertNotIn('""[Title/Abstract]', parameters["term"])
        self.assertEqual(publications, ())

    @patch("allelefounder.studies.bibliography_search.search_pubmed")
    @patch("allelefounder.studies.bibliography_search.search_europe_pmc")
    def test_bibliography_search_merges_both_catalogues_without_duplicates(
        self,
        mocked_europe_pmc,
        mocked_pubmed,
    ) -> None:
        shared = {
            "pmid": "12345678",
            "pmcid": "PMC1234567",
            "doi": "10.1/synthetic",
            "title": "DOCK6 variants in Adams-Oliver syndrome",
            "authors": "Martin et al.",
            "publication_year": 2026,
            "is_retracted": False,
        }
        mocked_europe_pmc.return_value = (
            OpenAccessPublication(
                **shared,
                abstract="Résumé court.",
                discovery_sources=(SOURCE_EUROPE_PMC,),
            ),
        )
        mocked_pubmed.return_value = (
            OpenAccessPublication(
                **shared,
                abstract="Résumé public plus complet pour la génération.",
                discovery_sources=(SOURCE_PUBMED,),
            ),
        )

        result = search_bibliography_sources(
            syndrome_name="Syndrome Adams Olivier",
            gene_symbol="DOCK6",
        )

        self.assertEqual(len(result.publications), 1)
        self.assertEqual(
            result.publications[0].discovery_sources,
            (SOURCE_EUROPE_PMC, SOURCE_PUBMED),
        )
        self.assertIn("plus complet", result.publications[0].abstract)
        mocked_europe_pmc.assert_called_once()
        mocked_pubmed.assert_called_once()

    @patch("allelefounder.studies.bibliography_search.search_pubmed")
    @patch("allelefounder.studies.bibliography_search.search_europe_pmc")
    def test_bibliography_search_keeps_pubmed_when_europe_pmc_is_unavailable(
        self,
        mocked_europe_pmc,
        mocked_pubmed,
    ) -> None:
        mocked_europe_pmc.side_effect = EuropePMCError("Diagnostic simulé.")
        mocked_pubmed.return_value = (
            OpenAccessPublication(
                pmid="12345678",
                pmcid="PMC1234567",
                doi="10.1/synthetic",
                title="DOCK6 variants in Adams-Oliver syndrome",
                authors="Martin et al.",
                publication_year=2026,
                abstract="Résumé public synthétique.",
                is_retracted=False,
                discovery_sources=(SOURCE_PUBMED,),
            ),
        )

        result = search_bibliography_sources(
            syndrome_name="Syndrome Adams Olivier",
            gene_symbol="DOCK6",
        )

        self.assertEqual(len(result.publications), 1)
        self.assertEqual(
            result.safe_diagnostic,
            "Source temporairement indisponible : Europe PMC.",
        )

    @override_settings(OPENAI_CLINICAL_MODEL="gpt-6-luna")
    @patch("allelefounder.studies.openai_clinical.urlopen")
    def test_openai_request_is_strict_not_stored_and_corpus_bound(
        self, mocked_urlopen
    ) -> None:
        output = {
            "clinical_description": _synthetic_clinical_description(),
            "source_claims": [
                {"pmcid": "PMC1234567", "claim": "Affirmation synthétique."}
            ],
        }
        mocked_urlopen.return_value = BytesIO(
            json.dumps(
                {
                    "output": [
                        {
                            "type": "message",
                            "content": [
                                {"type": "output_text", "text": json.dumps(output)}
                            ],
                        }
                    ]
                }
            ).encode()
        )

        draft = generate_clinical_draft(
            api_key="sk-synthetic-key",
            project_id="proj_synthetic",
            syndrome_name="Syndrome de démonstration",
            gene_symbol="GENE1",
            sources=(
                SourceExcerpt(
                    pmcid="PMC1234567",
                    title="Publication synthétique",
                    abstract="Résumé public synthétique.",
                ),
            ),
        )

        request = mocked_urlopen.call_args.args[0]
        body = json.loads(request.data)
        self.assertEqual(request.full_url, "https://api.openai.com/v1/responses")
        self.assertFalse(body["store"])
        self.assertTrue(body["text"]["format"]["strict"])
        self.assertEqual(body["max_output_tokens"], 8000)
        self.assertIn("1 000 et 3 000 mots", body["input"][0]["content"])
        self.assertNotIn("phenotype", body["input"][1]["content"].lower())
        self.assertEqual(draft.claims[0].pmcid, "PMC1234567")

    @patch("allelefounder.studies.openai_clinical.urlopen")
    def test_openai_rejects_a_citation_outside_the_verified_corpus(
        self, mocked_urlopen
    ) -> None:
        output = {
            "clinical_description": _synthetic_clinical_description(),
            "source_claims": [{"pmcid": "PMC9999999", "claim": "Citation absente."}],
        }
        mocked_urlopen.return_value = BytesIO(
            json.dumps(
                {
                    "output": [
                        {
                            "type": "message",
                            "content": [
                                {"type": "output_text", "text": json.dumps(output)}
                            ],
                        }
                    ]
                }
            ).encode()
        )

        with self.assertRaises(OpenAIClinicalError):
            generate_clinical_draft(
                api_key="sk-synthetic-key",
                project_id="",
                syndrome_name="Syndrome de démonstration",
                gene_symbol="GENE1",
                sources=(
                    SourceExcerpt(
                        pmcid="PMC1234567",
                        title="Publication synthétique",
                        abstract="Résumé public synthétique.",
                    ),
                ),
            )

    @patch("allelefounder.studies.openai_clinical.urlopen")
    def test_openai_rejects_a_draft_outside_the_word_range(
        self, mocked_urlopen
    ) -> None:
        output = {
            "clinical_description": _synthetic_clinical_description(999),
            "source_claims": [
                {"pmcid": "PMC1234567", "claim": "Affirmation synthétique."}
            ],
        }
        mocked_urlopen.return_value = BytesIO(
            json.dumps(
                {
                    "output": [
                        {
                            "type": "message",
                            "content": [
                                {"type": "output_text", "text": json.dumps(output)}
                            ],
                        }
                    ]
                }
            ).encode()
        )

        with self.assertRaisesRegex(
            OpenAIClinicalError, "brouillon OpenAI est invalide"
        ):
            generate_clinical_draft(
                api_key="sk-synthetic-key",
                project_id="",
                syndrome_name="Syndrome de démonstration",
                gene_symbol="GENE1",
                sources=(
                    SourceExcerpt(
                        pmcid="PMC1234567",
                        title="Publication synthétique",
                        abstract="Résumé public synthétique.",
                    ),
                ),
            )

    @patch("allelefounder.studies.openai_clinical.urlopen")
    def test_openai_reports_exhausted_credits_without_remote_message(
        self, mocked_urlopen
    ) -> None:
        remote_body = {
            "error": {
                "code": "credit_balance_exhausted",
                "message": "Détail distant sensible sk-synthetic-secret",
                "type": "insufficient_quota",
            }
        }
        mocked_urlopen.side_effect = HTTPError(
            url="https://api.openai.com/v1/responses",
            code=429,
            msg="Too Many Requests",
            hdrs={},
            fp=BytesIO(json.dumps(remote_body).encode()),
        )

        with self.assertRaisesRegex(
            OpenAIClinicalError,
            "Le compte API OpenAI n’a plus de crédits",
        ) as raised:
            generate_clinical_draft(
                api_key="sk-synthetic-key",
                project_id="",
                syndrome_name="Syndrome de démonstration",
                gene_symbol="GENE1",
                sources=(
                    SourceExcerpt(
                        pmcid="PMC1234567",
                        title="Publication synthétique",
                        abstract="Résumé public synthétique.",
                    ),
                ),
            )

        self.assertNotIn("sk-synthetic-secret", str(raised.exception))


class ClinicalResearchTaskTests(TestCase):
    def setUp(self) -> None:
        self.organization = Organization.objects.create(name="Laboratoire Alpha")
        self.user = User.objects.create_user(
            "analyst@example.test", "long-test-password-2026"
        )
        self.study = Study.objects.create(
            organization=self.organization,
            created_by=self.user,
            code="SYNTH-DOC",
            name="Documentation synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        self.context = StudyClinicalContext.objects.create(
            organization=self.organization,
            study=self.study,
            syndrome_name="Syndrome de démonstration",
            gene_symbol="GENE1",
            phenotype_terms="Terme synthétique non transmis",
            updated_by=self.user,
        )

    def test_search_queue_is_idempotent_and_does_not_require_openai(self) -> None:
        first = queue_clinical_research_task(
            organization=self.organization,
            study=self.study,
            actor=self.user,
            action=ClinicalResearchTask.Action.SEARCH_SOURCES,
        )
        second = queue_clinical_research_task(
            organization=self.organization,
            study=self.study,
            actor=self.user,
            action=ClinicalResearchTask.Action.SEARCH_SOURCES,
        )

        self.assertEqual(first.pk, second.pk)
        self.assertEqual(ClinicalResearchTask.objects.count(), 1)

    @patch("allelefounder.studies.clinical_research.search_bibliography_sources")
    def test_search_worker_stores_only_verified_open_references(
        self, mocked_search
    ) -> None:
        mocked_search.return_value = BibliographySearchResult(
            publications=(
                OpenAccessPublication(
                    pmid="12345678",
                    pmcid="PMC1234567",
                    doi="10.1/synthetic",
                    title="Publication synthétique",
                    authors="Martin et al.",
                    publication_year=2026,
                    abstract="Résumé public synthétique.",
                    is_retracted=False,
                    discovery_sources=(SOURCE_EUROPE_PMC, SOURCE_PUBMED),
                ),
            ),
        )
        task = queue_clinical_research_task(
            organization=self.organization,
            study=self.study,
            actor=self.user,
            action=ClinicalResearchTask.Action.SEARCH_SOURCES,
        )

        claim = claim_next_clinical_research_task()
        self.assertIsNotNone(claim)
        execute_claimed_clinical_research_task(claim)

        task.refresh_from_db()
        reference = StudyBibliographyReference.objects.get(study=self.study)
        self.assertEqual(task.status, ClinicalResearchTask.Status.SUCCEEDED)
        self.assertTrue(reference.can_be_cited)
        self.assertEqual(reference.abstract, "Résumé public synthétique.")
        self.assertEqual(
            reference.discovery_sources,
            [SOURCE_EUROPE_PMC, SOURCE_PUBMED],
        )
        reference.is_selected = False
        reference.is_dismissed = True
        reference.dismissed_by = self.user
        reference.dismissed_at = timezone.now()
        reference.full_clean()
        reference.save()

        refreshed_task = queue_clinical_research_task(
            organization=self.organization,
            study=self.study,
            actor=self.user,
            action=ClinicalResearchTask.Action.SEARCH_SOURCES,
        )
        refreshed_claim = claim_next_clinical_research_task()
        self.assertIsNotNone(refreshed_claim)
        execute_claimed_clinical_research_task(refreshed_claim)

        refreshed_task.refresh_from_db()
        reference.refresh_from_db()
        self.assertEqual(refreshed_task.status, ClinicalResearchTask.Status.SUCCEEDED)
        self.assertTrue(reference.is_dismissed)
        self.assertEqual(mocked_search.call_count, 2)
        mocked_search.assert_called_with(
            syndrome_name="Syndrome de démonstration",
            gene_symbol="GENE1",
        )

    @patch("allelefounder.studies.clinical_research.search_bibliography_sources")
    def test_worker_marks_task_stale_before_any_external_call(
        self, mocked_search
    ) -> None:
        task = queue_clinical_research_task(
            organization=self.organization,
            study=self.study,
            actor=self.user,
            action=ClinicalResearchTask.Action.SEARCH_SOURCES,
        )
        self.context.gene_symbol = "GENE2"
        self.context.save(update_fields=("gene_symbol", "updated_at"))

        claim = claim_next_clinical_research_task()
        self.assertIsNotNone(claim)
        execute_claimed_clinical_research_task(claim)

        task.refresh_from_db()
        self.assertEqual(task.status, ClinicalResearchTask.Status.STALE)
        mocked_search.assert_not_called()

    @patch("allelefounder.studies.clinical_research.search_bibliography_sources")
    def test_new_search_replaces_the_visible_corpus(self, mocked_search) -> None:
        def result(pmid: str, pmcid: str) -> BibliographySearchResult:
            return BibliographySearchResult(
                publications=(
                    OpenAccessPublication(
                        pmid=pmid,
                        pmcid=pmcid,
                        doi=f"10.1/{pmid}",
                        title=f"Publication {pmcid}",
                        authors="Martin et al.",
                        publication_year=2026,
                        abstract="Résumé public synthétique.",
                        is_retracted=False,
                        discovery_sources=(SOURCE_PUBMED,),
                    ),
                ),
            )

        mocked_search.side_effect = (
            result("12345678", "PMC1234567"),
            result("87654321", "PMC7654321"),
        )

        for _ in range(2):
            queue_clinical_research_task(
                organization=self.organization,
                study=self.study,
                actor=self.user,
                action=ClinicalResearchTask.Action.SEARCH_SOURCES,
            )
            claim = claim_next_clinical_research_task()
            self.assertIsNotNone(claim)
            execute_claimed_clinical_research_task(claim)

        current_references = StudyBibliographyReference.objects.filter(
            study=self.study,
            is_in_current_corpus=True,
        )
        archived_reference = StudyBibliographyReference.objects.get(
            study=self.study,
            pmcid="PMC1234567",
        )
        self.assertEqual(
            list(current_references.values_list("pmcid", flat=True)),
            ["PMC7654321"],
        )
        self.assertFalse(archived_reference.is_in_current_corpus)
        self.assertEqual(
            StudyBibliographyReference.objects.filter(study=self.study).count(),
            2,
        )

    def test_generation_requires_verified_personal_connection(self) -> None:
        self._selected_reference()

        with self.assertRaises(ValidationError):
            queue_clinical_research_task(
                organization=self.organization,
                study=self.study,
                actor=self.user,
                action=ClinicalResearchTask.Action.GENERATE_DRAFT,
            )

    @patch("allelefounder.studies.clinical_research.generate_clinical_revision")
    def test_local_revision_requires_explicit_application(
        self, mocked_revision
    ) -> None:
        from allelefounder.studies.scientific_synthesis import ClinicalRevision

        description = _synthetic_clinical_description()
        self.context.clinical_description = description
        self.context.save(update_fields=("clinical_description", "updated_at"))
        PersonalOpenAICredential.objects.create(
            user=self.user,
            encrypted_api_key=encrypt_api_key("sk-synthetic-personal-key"),
            key_hint="-key",
            status=PersonalOpenAICredential.Status.VERIFIED,
        )
        mocked_revision.return_value = ClinicalRevision(
            revised_text="terme0",
            change_summary="Le premier terme a été corrigé.",
        )
        proposal = queue_clinical_revision(
            organization=self.organization,
            study=self.study,
            actor=self.user,
            expected_revision=self.study.revision,
            source_excerpt="mot0",
            selection_start=0,
            selection_end=4,
            request_kind=ClinicalRevisionProposal.RequestKind.REVISION,
            instruction="Remplacer le premier terme.",
        )

        claim = claim_next_clinical_research_task()
        self.assertIsNotNone(claim)
        execute_claimed_clinical_research_task(claim)

        proposal.refresh_from_db()
        self.context.refresh_from_db()
        self.assertEqual(proposal.status, ClinicalRevisionProposal.Status.READY)
        self.assertEqual(self.context.clinical_description, description)

        apply_clinical_revision(
            organization=self.organization,
            study=self.study,
            actor=self.user,
            expected_revision=self.study.revision,
            proposal_public_id=str(proposal.public_id),
        )

        proposal.refresh_from_db()
        self.context.refresh_from_db()
        self.assertEqual(proposal.status, ClinicalRevisionProposal.Status.APPLIED)
        self.assertTrue(self.context.clinical_description.startswith("terme0 mot1"))
        self.assertEqual(self.context.status, StudyClinicalContext.Status.DRAFT)

    @patch("allelefounder.studies.clinical_research.generate_clinical_explanation")
    def test_explanation_is_read_only_and_cannot_be_applied(
        self, mocked_explanation
    ) -> None:
        from allelefounder.studies.scientific_synthesis import ClinicalExplanation

        description = _synthetic_clinical_description()
        self.context.clinical_description = description
        self.context.save(update_fields=("clinical_description", "updated_at"))
        PersonalOpenAICredential.objects.create(
            user=self.user,
            encrypted_api_key=encrypt_api_key("sk-synthetic-personal-key"),
            key_hint="-key",
            status=PersonalOpenAICredential.Status.VERIFIED,
        )
        mocked_explanation.return_value = ClinicalExplanation(
            explanation_text="Définition synthétique accessible.",
            scope_note="Explication générale.",
        )
        proposal = queue_clinical_revision(
            organization=self.organization,
            study=self.study,
            actor=self.user,
            expected_revision=self.study.revision,
            source_excerpt="mot0",
            selection_start=0,
            selection_end=4,
            request_kind=ClinicalRevisionProposal.RequestKind.EXPLANATION,
            instruction="Expliquez ce terme.",
        )

        claim = claim_next_clinical_research_task()
        self.assertIsNotNone(claim)
        execute_claimed_clinical_research_task(claim)

        proposal.refresh_from_db()
        self.context.refresh_from_db()
        self.assertEqual(proposal.status, ClinicalRevisionProposal.Status.READY)
        self.assertEqual(
            proposal.explanation_text,
            "Définition synthétique accessible.",
        )
        self.assertEqual(self.context.clinical_description, description)
        with self.assertRaisesRegex(ValidationError, "ne peut pas modifier"):
            apply_clinical_revision(
                organization=self.organization,
                study=self.study,
                actor=self.user,
                expected_revision=self.study.revision,
                proposal_public_id=str(proposal.public_id),
            )

    @patch("allelefounder.studies.clinical_research._prepare_reference_evidence")
    @patch("allelefounder.studies.clinical_research.generate_scientific_synthesis")
    def test_generation_updates_a_draft_and_never_validates_it(
        self, mocked_generation, mocked_preparation
    ) -> None:
        from allelefounder.studies.scientific_synthesis import (
            EvidenceCard,
            ScientificSynthesis,
            SynthesisClaim,
        )

        reference = self._selected_reference()
        PersonalOpenAICredential.objects.create(
            user=self.user,
            encrypted_api_key=encrypt_api_key("sk-synthetic-personal-key"),
            key_hint="-key",
            status=PersonalOpenAICredential.Status.VERIFIED,
        )
        mocked_preparation.return_value = EvidenceCard(
            pmcid=reference.pmcid,
            role="CORE_TARGET",
            input_scope="FULL_TEXT",
            study_type="Série de cas",
            population="Population synthétique",
            phenotypes=("Phénotype synthétique",),
            genetics=("Variant synthétique",),
            inheritance="Autosomique récessive",
            methods=("Séquençage",),
            key_results=("Résultat synthétique",),
            mechanisms=("Mécanisme synthétique",),
            limitations=("Petit effectif",),
            evidence_locations=("Résultats",),
        )
        mocked_generation.return_value = ScientificSynthesis(
            description="Brouillon clinique synthétique.",
            outline=("Périmètre", "Données propres au gène"),
            claims=(
                SynthesisClaim(
                    pmcid=reference.pmcid,
                    claim="Affirmation documentaire synthétique.",
                ),
            ),
            citation_order=(reference.pmcid,),
        )
        task = queue_clinical_research_task(
            organization=self.organization,
            study=self.study,
            actor=self.user,
            action=ClinicalResearchTask.Action.GENERATE_DRAFT,
        )

        claim = claim_next_clinical_research_task()
        self.assertIsNotNone(claim)
        execute_claimed_clinical_research_task(claim)

        task.refresh_from_db()
        self.context.refresh_from_db()
        reference.refresh_from_db()
        self.assertEqual(task.status, ClinicalResearchTask.Status.SUCCEEDED)
        self.assertEqual(
            self.context.clinical_description,
            "Brouillon clinique synthétique.",
        )
        self.assertEqual(self.context.status, StudyClinicalContext.Status.DRAFT)
        self.assertEqual(
            self.context.synthesis_outline,
            ["Périmètre", "Données propres au gène"],
        )
        self.assertEqual(self.context.synthesis_citation_order, [reference.pmcid])
        self.assertIn("Affirmation documentaire", reference.claims)

    def _selected_reference(self) -> StudyBibliographyReference:
        checked_at = timezone.now()
        return StudyBibliographyReference.objects.create(
            organization=self.organization,
            study=self.study,
            clinical_context=self.context,
            provider=StudyBibliographyReference.Provider.EUROPE_PMC,
            provider_identifier="PMC1234567",
            discovery_sources=[StudyBibliographyReference.Provider.EUROPE_PMC],
            title="Publication synthétique",
            authors="Martin et al.",
            publication_year=2026,
            pmid="12345678",
            pmcid="PMC1234567",
            abstract="Résumé public synthétique.",
            full_text_url="https://europepmc.org/articles/PMC1234567",
            verification_status=(
                StudyBibliographyReference.VerificationStatus.VERIFIED
            ),
            access_status=StudyBibliographyReference.AccessStatus.OPEN,
            publication_status=StudyBibliographyReference.PublicationStatus.CURRENT,
            is_selected=True,
            identity_checked_at=checked_at,
            access_checked_at=checked_at,
        )
