/* ============================================================
   clinical-report-preview.js
   Rôle : copier une sélection exacte vers la demande de révision IA.
   Pages concernées : aperçu clinique non publié.
   Accroches : js-clinical-revision-*.
   ============================================================ */

import { initializeClinicalAssistant } from './clinical-assistant-panel.js';
import {
  getRevisionSelectionReplacementIssue,
  getRevisionSelectionIssue,
  hasRevisionSelectionChanged,
  resolveAssistantPanelHeight,
  resolveRevisionCaptureAction,
  resolveRevisionTriggerPosition,
} from './clinical-revision-selection.js';

const MAX_SELECTION_LENGTH = 6000;

const source = document.querySelector('.js-clinical-revision-source');
const captureButton = document.querySelector('.js-clinical-revision-capture');
const pageScrollContainer = document.querySelector('[data-page-scroll-container]');
const revisionWorkspace = document.querySelector('.js-clinical-revision-workspace');
const revisionPanel = document.querySelector('.js-clinical-revision-panel');
const closeButton = document.querySelector('.js-clinical-revision-close');

let lastPanelTrigger = null;
let positionFrameId = null;

/**
 * Calcule les bornes de la sélection dans le texte source rendu.
 * @returns {{text: string, start: number, end: number, rect: DOMRect}|null} Sélection contrôlée.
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
  return text
    ? { text, start, end: start + text.length, rect: range.getBoundingClientRect() }
    : null;
}

function showFeedback(message, isError = false) {
  const feedback = revisionPanel?.querySelector('.js-clinical-revision-feedback');
  if (!feedback) {
    return;
  }
  feedback.textContent = message;
  feedback.dataset.state = isError ? 'error' : 'ready';
  feedback.hidden = !message;
}

function updateRevisionSelectionFields(revisionForm, selected) {
  const excerptField = revisionForm.querySelector('.js-clinical-revision-excerpt');
  const startField = revisionForm.querySelector('.js-clinical-revision-selection-start');
  const endField = revisionForm.querySelector('.js-clinical-revision-selection-end');
  const excerptPreview = revisionPanel?.querySelector('.js-clinical-revision-excerpt-preview');
  if (!excerptField || !startField || !endField || !excerptPreview) {
    return false;
  }
  const currentSelection = {
    text: excerptField.value,
    start: Number(startField.value),
    end: Number(endField.value),
  };
  if (hasRevisionSelectionChanged(currentSelection, selected)) {
    revisionPanel.querySelector('.js-clinical-assistant-thread')?.replaceChildren();
  }
  excerptField.value = selected.text;
  startField.value = String(selected.start);
  endField.value = String(selected.end);
  excerptPreview.textContent = selected.text;
  return true;
}

function focusRevisionPanel() {
  const revisionForm = revisionPanel?.querySelector('.js-clinical-revision-form');
  const instructionField = revisionForm?.querySelector('.js-clinical-revision-instruction');
  if (instructionField) {
    instructionField.focus();
    return;
  }
  revisionPanel?.focus();
}

/**
 * Ouvre l'assistant dans l'espace latéral sans bloquer la lecture du document.
 * @param {HTMLElement|null} trigger Élément auquel rendre le focus à la fermeture.
 * @param {boolean} shouldMoveFocus Indique si l'ouverture résulte d'une action utilisateur.
 * @returns {void}
 */
function openRevisionPanel(trigger = null, shouldMoveFocus = true) {
  if (!revisionPanel || !revisionWorkspace) {
    return;
  }
  lastPanelTrigger = trigger;
  revisionPanel.hidden = false;
  revisionWorkspace.dataset.clinicalAssistantOpen = 'true';
  updateRevisionPanelHeight();
  captureButton?.setAttribute('hidden', '');
  if (shouldMoveFocus) {
    focusRevisionPanel();
  }
}

function updateRevisionPanelHeight() {
  if (!revisionPanel) {
    return;
  }
  const rootStyles = window.getComputedStyle(document.documentElement);
  const gap = Number.parseFloat(rootStyles.getPropertyValue('--space-5')) || 24;
  const panelTop = revisionPanel.getBoundingClientRect().top;
  const workspaceBottom = pageScrollContainer?.getBoundingClientRect().bottom ?? window.innerHeight;
  const panelHeight = resolveAssistantPanelHeight(workspaceBottom, panelTop, gap);
  revisionPanel.style.setProperty('--clinical-assistant-panel-height', `${panelHeight}px`);
}

function closeRevisionPanel() {
  if (!revisionPanel || !revisionWorkspace) {
    return;
  }
  revisionPanel.hidden = true;
  delete revisionWorkspace.dataset.clinicalAssistantOpen;
  if (lastPanelTrigger?.isConnected && lastPanelTrigger !== captureButton) {
    lastPanelTrigger.focus();
  } else {
    source?.focus();
  }
}

/**
 * Ancre le bouton à la sélection rendue et le maintient dans la fenêtre.
 * @param {DOMRect} selectionRect Rectangle de la sélection courante.
 * @returns {void}
 */
function positionCaptureButton(selectionRect) {
  if (!captureButton) {
    return;
  }
  const rootStyles = window.getComputedStyle(document.documentElement);
  const gap = Number.parseFloat(rootStyles.getPropertyValue('--space-3')) || 12;
  const triggerRect = captureButton.getBoundingClientRect();
  const position = resolveRevisionTriggerPosition(
    selectionRect,
    { width: triggerRect.width, height: triggerRect.height },
    { width: window.innerWidth, height: window.innerHeight },
    gap,
  );
  captureButton.style.setProperty('--clinical-revision-trigger-x', `${position.x}px`);
  captureButton.style.setProperty('--clinical-revision-trigger-y', `${position.y}px`);
}

/**
 * Copie une sélection valide dans le formulaire sans modifier le brouillon.
 * @param {{text: string, start: number, end: number}} selected Sélection contrôlée.
 * @returns {boolean} true lorsque la demande peut être saisie.
 */
function prepareRevisionRequest(selected) {
  const revisionForm = revisionPanel?.querySelector('.js-clinical-revision-form');
  if (!revisionForm) {
    return false;
  }
  const replacementIssue = getRevisionSelectionReplacementIssue(
    revisionForm.getAttribute('aria-busy') === 'true',
    Boolean(revisionPanel.querySelector('.js-clinical-revision-action-form')),
  );
  if (replacementIssue === 'busy') {
    showFeedback('Attendez la réponse en cours avant de sélectionner un autre passage.', true);
    return false;
  }
  if (replacementIssue === 'pending-decision') {
    showFeedback('Appliquez ou écartez la révision avant de sélectionner un autre passage.', true);
    return false;
  }
  const selectionIssue = getRevisionSelectionIssue(selected.text, MAX_SELECTION_LENGTH);
  if (selectionIssue === 'too-long') {
    showFeedback('La sélection doit contenir au maximum 6 000 caractères.', true);
    return false;
  }
  if (selectionIssue === 'empty') {
    showFeedback('Sélectionnez un passage contenant du texte.', true);
    return false;
  }
  if (!updateRevisionSelectionFields(revisionForm, selected)) {
    return false;
  }
  const followupForm = revisionForm.closest('.js-clinical-assistant-followup-form');
  if (followupForm) {
    followupForm.hidden = false;
  }
  showFeedback('');
  return true;
}

function captureSelection() {
  const selected = readSourceSelection();
  const action = resolveRevisionCaptureAction(
    Boolean(selected),
    selected ? prepareRevisionRequest(selected) : false,
  );
  if (action === 'ignore') {
    return;
  }
  openRevisionPanel(captureButton);
}

function updateCaptureButton() {
  if (!captureButton) {
    return;
  }
  if (revisionPanel && !revisionPanel.hidden) {
    captureButton.hidden = true;
    return;
  }
  const selected = readSourceSelection();
  const hasValidSelection =
    selected && getRevisionSelectionIssue(selected.text, MAX_SELECTION_LENGTH) === null;
  captureButton.hidden = !hasValidSelection;
  if (!hasValidSelection) {
    return;
  }
  if (positionFrameId !== null) {
    window.cancelAnimationFrame(positionFrameId);
  }
  positionFrameId = window.requestAnimationFrame(() => {
    positionCaptureButton(selected.rect);
    positionFrameId = null;
  });
}

function handleSourceSelectionComplete() {
  if (!revisionPanel || revisionPanel.hidden) {
    return;
  }
  const selected = readSourceSelection();
  if (selected) {
    prepareRevisionRequest(selected);
  }
}

function handleSourceContextMenu(event) {
  const selected = readSourceSelection();
  const action = resolveRevisionCaptureAction(
    Boolean(selected),
    selected ? prepareRevisionRequest(selected) : false,
  );
  if (action === 'ignore') {
    return;
  }
  event.preventDefault();
  openRevisionPanel(source);
}

function handlePanelKeydown(event) {
  if (event.key === 'Escape' && revisionPanel && !revisionPanel.hidden) {
    event.preventDefault();
    closeRevisionPanel();
  }
}

captureButton?.addEventListener('mousedown', (event) => event.preventDefault());
captureButton?.addEventListener('click', captureSelection);
closeButton?.addEventListener('click', closeRevisionPanel);
source?.addEventListener('contextmenu', handleSourceContextMenu);
source?.addEventListener('pointerup', handleSourceSelectionComplete);
source?.addEventListener('keyup', handleSourceSelectionComplete);
document.addEventListener('selectionchange', updateCaptureButton);
document.addEventListener('keydown', handlePanelKeydown);
window.addEventListener('resize', () => {
  updateCaptureButton();
  updateRevisionPanelHeight();
});
window.addEventListener('scroll', updateCaptureButton, { passive: true });
pageScrollContainer?.addEventListener('scroll', updateCaptureButton, { passive: true });

if (revisionPanel) {
  initializeClinicalAssistant({
    panel: revisionPanel,
    source,
    isTaskActive: revisionWorkspace?.dataset.clinicalTaskActive === 'true',
  });
}
