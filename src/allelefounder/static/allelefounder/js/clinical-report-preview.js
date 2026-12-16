/* ============================================================
   clinical-report-preview.js
   Rôle : copier une sélection exacte vers la demande de révision IA.
   Pages concernées : aperçu clinique non publié.
   Accroches : js-clinical-revision-*.
   ============================================================ */

import './clinical-task-monitor.js';

const source = document.querySelector('.js-clinical-revision-source');
const captureButton = document.querySelector('.js-clinical-revision-capture');
const revisionForm = document.querySelector('.js-clinical-revision-form');
const feedback = document.querySelector('.js-clinical-revision-feedback');

/**
 * Calcule les bornes de la sélection dans le texte source rendu.
 * @returns {{text: string, start: number, end: number}|null} Sélection contrôlée.
 */
function readSourceSelection() {
  const selection = window.getSelection();
  if (!source || !selection || selection.rangeCount !== 1 || selection.isCollapsed) {
    return null;
  }
  const range = selection.getRangeAt(0);
  if (!source.contains(range.startContainer) || !source.contains(range.endContainer)) {
    return null;
  }
  const prefixRange = document.createRange();
  prefixRange.selectNodeContents(source);
  prefixRange.setEnd(range.startContainer, range.startOffset);
  const text = range.toString();
  const start = prefixRange.toString().length;
  return text ? { text, start, end: start + text.length } : null;
}

function showFeedback(message, isError = false) {
  if (!feedback) {
    return;
  }
  feedback.textContent = message;
  feedback.dataset.state = isError ? 'error' : 'ready';
}

function captureSelection() {
  const selected = readSourceSelection();
  if (!revisionForm || !selected) {
    showFeedback('Sélectionnez d’abord un passage dans la synthèse.', true);
    return;
  }
  const excerptField = revisionForm.querySelector('.js-clinical-revision-excerpt');
  const startField = revisionForm.querySelector('.js-clinical-revision-selection-start');
  const endField = revisionForm.querySelector('.js-clinical-revision-selection-end');
  const instructionField = revisionForm.querySelector('.js-clinical-revision-instruction');
  if (!excerptField || !startField || !endField || selected.text.length > 6000) {
    showFeedback('La sélection doit contenir au maximum 6 000 caractères.', true);
    return;
  }
  excerptField.value = selected.text;
  startField.value = String(selected.start);
  endField.value = String(selected.end);
  showFeedback('Le passage est prêt. Décrivez maintenant la correction attendue.');
  instructionField?.focus();
}

captureButton?.addEventListener('mousedown', (event) => event.preventDefault());
captureButton?.addEventListener('click', captureSelection);
