import assert from 'node:assert/strict';
import test from 'node:test';

import {
  mergeAnalysisRequirements,
  parseSectionList,
  REQUIREMENT_LEVELS,
} from '../../src/allelefounder/static/allelefounder/js/analysis-requirements.js';

const SECTIONS = ['TARGET', 'FAMILIES', 'GROUPS', 'SOURCES', 'GENOTYPES'];

test('une sélection vide laisse toutes les sections accessibles', () => {
  const requirements = mergeAnalysisRequirements(SECTIONS, []);

  SECTIONS.forEach((section) => {
    assert.equal(requirements.get(section), REQUIREMENT_LEVELS.UNRESTRICTED);
  });
});

test('KING rend les familles facultatives et les sources requises', () => {
  const requirements = mergeAnalysisRequirements(SECTIONS, [
    {
      requiredSections: parseSectionList('SOURCES'),
      optionalSections: parseSectionList('FAMILIES'),
    },
  ]);

  assert.equal(requirements.get('SOURCES'), REQUIREMENT_LEVELS.REQUIRED);
  assert.equal(requirements.get('FAMILIES'), REQUIREMENT_LEVELS.OPTIONAL);
  assert.equal(requirements.get('TARGET'), REQUIREMENT_LEVELS.NOT_REQUIRED);
  assert.equal(requirements.get('GROUPS'), REQUIREMENT_LEVELS.NOT_REQUIRED);
  assert.equal(requirements.get('GENOTYPES'), REQUIREMENT_LEVELS.NOT_REQUIRED);
});

test('un besoin requis gagne sur un besoin facultatif', () => {
  const requirements = mergeAnalysisRequirements(SECTIONS, [
    {
      requiredSections: parseSectionList('SOURCES'),
      optionalSections: parseSectionList('FAMILIES'),
    },
    {
      requiredSections: parseSectionList('TARGET,FAMILIES,GROUPS,SOURCES,GENOTYPES'),
      optionalSections: new Set(),
    },
  ]);

  SECTIONS.forEach((section) => {
    assert.equal(requirements.get(section), REQUIREMENT_LEVELS.REQUIRED);
  });
});
