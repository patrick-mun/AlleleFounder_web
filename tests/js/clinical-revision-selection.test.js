import assert from 'node:assert/strict';
import test from 'node:test';

import {
  getAssistanceBusyLabel,
  getAssistanceSubmitLabel,
  getRevisionSelectionReplacementIssue,
  getRevisionSelectionIssue,
  hasRevisionSelectionChanged,
  resolveAssistantPanelHeight,
  resolveAssistantResponseAction,
  resolveRevisionCaptureAction,
  resolveRevisionTriggerPosition,
  shouldClearAssistantNotice,
} from '../../src/allelefounder/static/allelefounder/js/clinical-revision-selection.js';

test('un passage textuel dans la limite peut être révisé', () => {
  assert.equal(getRevisionSelectionIssue('Passage synthétique [1].', 6000), null);
});

test('une sélection vide ou seulement composée d’espaces est refusée', () => {
  assert.equal(getRevisionSelectionIssue('', 6000), 'empty');
  assert.equal(getRevisionSelectionIssue('\n  ', 6000), 'empty');
});

test('une sélection dépassant la limite est refusée', () => {
  assert.equal(getRevisionSelectionIssue('texte', 4), 'too-long');
});

test('le libellé distingue clairement explication et révision', () => {
  assert.equal(getAssistanceSubmitLabel('EXPLANATION'), 'Obtenir l’explication');
  assert.equal(getAssistanceSubmitLabel('REVISION'), 'Préparer la révision');
  assert.equal(getAssistanceBusyLabel('EXPLANATION'), 'Préparation de l’explication…');
  assert.equal(getAssistanceBusyLabel('REVISION'), 'Préparation de la révision…');
});

test('une réponse en attente conserve le formulaire affiché', () => {
  assert.equal(resolveAssistantResponseAction(202), 'wait');
  assert.equal(resolveAssistantResponseAction(200), 'render');
});

test('une nouvelle demande retire la confirmation devenue obsolète', () => {
  assert.equal(shouldClearAssistantNotice(true, 202), true);
  assert.equal(shouldClearAssistantNotice(false, 202), false);
  assert.equal(shouldClearAssistantNotice(true, 200), false);
});

test('le fil est conservé pour le même passage et réinitialisé pour une autre sélection', () => {
  const current = { text: 'Passage synthétique.', start: 10, end: 31 };
  assert.equal(hasRevisionSelectionChanged(current, { ...current }), false);
  assert.equal(
    hasRevisionSelectionChanged(current, { text: 'Autre passage.', start: 32, end: 46 }),
    true,
  );
  assert.equal(
    hasRevisionSelectionChanged(current, { text: current.text, start: 40, end: 61 }),
    true,
  );
});

test('une sélection ouverte respecte le traitement et la décision humaine en attente', () => {
  assert.equal(getRevisionSelectionReplacementIssue(false, false), null);
  assert.equal(getRevisionSelectionReplacementIssue(true, false), 'busy');
  assert.equal(getRevisionSelectionReplacementIssue(false, true), 'pending-decision');
  assert.equal(getRevisionSelectionReplacementIssue(true, true), 'busy');
});

test('le déclencheur rouvre le panneau même si le passage ne peut pas être remplacé', () => {
  assert.equal(resolveRevisionCaptureAction(false, false), 'ignore');
  assert.equal(resolveRevisionCaptureAction(true, true), 'open-updated');
  assert.equal(resolveRevisionCaptureAction(true, false), 'open-current');
});

test('le déclencheur se place sous la fin de la sélection quand la place suffit', () => {
  assert.deepEqual(
    resolveRevisionTriggerPosition(
      { left: 100, right: 320, top: 120, bottom: 160 },
      { width: 140, height: 44 },
      { width: 1024, height: 768 },
      12,
    ),
    { x: 180, y: 172 },
  );
});

test('le déclencheur bascule au-dessus et reste contenu près des bords', () => {
  assert.deepEqual(
    resolveRevisionTriggerPosition(
      { left: 4, right: 90, top: 690, bottom: 730 },
      { width: 140, height: 44 },
      { width: 320, height: 740 },
      12,
    ),
    { x: 12, y: 634 },
  );
});

test('le panneau reste dans la hauteur visible avec ses marges', () => {
  assert.equal(resolveAssistantPanelHeight(800, 160, 24), 616);
  assert.equal(resolveAssistantPanelHeight(800, 0, 24), 752);
  assert.equal(resolveAssistantPanelHeight(30, 24, 24), 0);
});

test('le panneau s’arrête avant le footer qui borne la zone de travail', () => {
  assert.equal(resolveAssistantPanelHeight(740, 160, 24), 556);
});
