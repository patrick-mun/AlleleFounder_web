/* ============================================================
   clinical-assistant-panel.js
   Rôle : maintenir le fil asynchrone de l'assistant sans navigation de page.
   Pages concernées : aperçu clinique non publié.
   Accroches : js-clinical-assistant-*, js-clinical-revision-*.
   ============================================================ */

import {
  getAssistanceBusyLabel,
  getAssistanceSubmitLabel,
  shouldClearAssistantNotice,
} from './clinical-revision-selection.js';

const POLL_INTERVAL_MS = 2000;
const REQUEST_TIMEOUT_MS = 10000;
const MAX_POLL_ATTEMPTS = 150;

/**
 * Extrait le nouveau contenu du panneau depuis un fragment HTML de même origine.
 * @param {string} html Fragment rendu par Django.
 * @returns {HTMLElement|null} Contenu importable dans le document courant.
 */
function parseAssistantContent(html) {
  const parsed = new DOMParser().parseFromString(html, 'text/html');
  const content = parsed.querySelector('.js-clinical-revision-content');
  return content instanceof HTMLElement ? content : null;
}

/**
 * Extrait uniquement la réponse afin de conserver le formulaire et sa position.
 * @param {string} html Fragment rendu par Django.
 * @returns {HTMLElement|null} Réponse importable dans le fil courant.
 */
function parseAssistantResponse(html) {
  const parsed = new DOMParser().parseFromString(html, 'text/html');
  const response = parsed.querySelector('.js-clinical-assistant-response');
  return response instanceof HTMLElement ? response : null;
}

function updateAssistanceMode(panel) {
  const submitButton = panel.querySelector('.js-clinical-assistance-submit');
  const submitLabel = submitButton?.querySelector('.js-clinical-assistance-submit-label');
  const modeFields = panel.querySelectorAll('[data-clinical-assistance-mode]');
  const selectedMode = Array.from(modeFields).find((field) => field.checked)?.value;
  const form = submitButton?.closest('.js-clinical-revision-form');
  if (submitLabel && form?.getAttribute('aria-busy') !== 'true') {
    submitLabel.textContent = getAssistanceSubmitLabel(selectedMode);
  }
}

function replaceAssistantContent(panel, html) {
  const currentContent = panel.querySelector('.js-clinical-revision-content');
  const nextContent = parseAssistantContent(html);
  if (!currentContent || !nextContent) {
    return false;
  }
  currentContent.replaceWith(document.importNode(nextContent, true));
  updateAssistanceMode(panel);
  return true;
}

function removeActiveAssistantResponse(panel) {
  panel.querySelector('.js-clinical-assistant-response[data-assistant-state="active"]')?.remove();
}

function updateAssistantResponse(panel, html) {
  const thread = panel.querySelector('.js-clinical-assistant-thread');
  const nextResponse = parseAssistantResponse(html);
  if (!thread || !nextResponse) {
    return false;
  }
  removeActiveAssistantResponse(panel);
  thread.append(document.importNode(nextResponse, true));
  return true;
}

function isInteractiveControl(control) {
  const isVisibleInput = control instanceof HTMLInputElement && control.type !== 'hidden';
  return (
    control instanceof HTMLButtonElement ||
    control instanceof HTMLTextAreaElement ||
    control instanceof HTMLSelectElement ||
    isVisibleInput
  );
}

function setFormBusy(form, isBusy) {
  form.setAttribute('aria-busy', isBusy ? 'true' : 'false');
  for (const control of form.elements) {
    if (isInteractiveControl(control)) {
      control.disabled = isBusy;
    }
  }
  const submitLabel = form.querySelector('.js-clinical-assistance-submit-label');
  const selectedMode = Array.from(form.querySelectorAll('[data-clinical-assistance-mode]')).find(
    (field) => field.checked,
  )?.value;
  if (submitLabel) {
    submitLabel.textContent = isBusy
      ? getAssistanceBusyLabel(selectedMode)
      : getAssistanceSubmitLabel(selectedMode);
  }
}

function showRequestError(form, message) {
  const feedback =
    form.querySelector('.js-clinical-revision-feedback') ||
    form
      .closest('.js-clinical-assistant-panel')
      ?.querySelector('.js-clinical-assistant-transport-error');
  if (feedback) {
    feedback.textContent = message;
    feedback.dataset.state = 'error';
    feedback.hidden = false;
  }
}

async function fetchWithTimeout(url, options = {}) {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } finally {
    window.clearTimeout(timeoutId);
  }
}

async function readJsonResponse(response) {
  try {
    return await response.json();
  } catch {
    return {};
  }
}

function stopPolling(controller) {
  if (controller.pollTimerId !== null) {
    window.clearTimeout(controller.pollTimerId);
    controller.pollTimerId = null;
  }
}

function showPollingInterruption(panel) {
  const monitor = panel.querySelector('.js-clinical-assistant-monitor');
  const retryButton = panel.querySelector('.js-clinical-assistant-retry');
  monitor?.removeAttribute('hidden');
  if (retryButton instanceof HTMLButtonElement) {
    retryButton.disabled = false;
  }
}

function hidePollingInterruption(panel) {
  panel.querySelector('.js-clinical-assistant-monitor')?.setAttribute('hidden', '');
}

function scheduleStatusCheck(controller) {
  stopPolling(controller);
  controller.pollTimerId = window.setTimeout(
    () => checkAssistantStatus(controller),
    POLL_INTERVAL_MS,
  );
}

/**
 * Interroge la proposition courante et ajoute la réponse lorsqu'elle est terminée.
 * @param {object} controller État mutable limité au transport du panneau.
 * @returns {Promise<void>}
 */
async function checkAssistantStatus(controller) {
  if (!controller.statusUrl || controller.pollAttempt >= MAX_POLL_ATTEMPTS) {
    showPollingInterruption(controller.panel);
    return;
  }
  controller.pollAttempt += 1;
  let response;
  try {
    response = await fetchWithTimeout(controller.statusUrl, {
      cache: 'no-store',
      credentials: 'same-origin',
      headers: { Accept: 'application/json' },
    });
  } catch {
    scheduleStatusCheck(controller);
    return;
  }
  const payload = await readJsonResponse(response);
  if (response.status === 202) {
    scheduleStatusCheck(controller);
    return;
  }
  if (!response.ok || !updateAssistantResponse(controller.panel, payload.content_html || '')) {
    showPollingInterruption(controller.panel);
    return;
  }
  stopPolling(controller);
  const requestForm = controller.panel.querySelector('.js-clinical-revision-form');
  if (requestForm instanceof HTMLFormElement) {
    setFormBusy(requestForm, false);
  }
}

function startAssistantPolling(controller, form, payload) {
  if (!payload.status_url) {
    setFormBusy(form, false);
    showRequestError(form, 'Le suivi de la réponse ne peut pas démarrer.');
    return false;
  }
  controller.statusUrl = payload.status_url;
  controller.panel.dataset.clinicalRevisionStatusUrl = controller.statusUrl;
  controller.pollAttempt = 0;
  scheduleStatusCheck(controller);
  return true;
}

function handleSuccessfulSubmit(controller, form, response, payload) {
  const isRequestForm = form.matches('.js-clinical-revision-form');
  if (shouldClearAssistantNotice(isRequestForm, response.status)) {
    controller.panel.querySelector('.js-clinical-assistant-notice')?.remove();
    startAssistantPolling(controller, form, payload);
    return;
  }
  if (!replaceAssistantContent(controller.panel, payload.content_html || '')) {
    setFormBusy(form, false);
    showRequestError(form, 'La réponse reçue ne peut pas être affichée.');
    return;
  }
  if (payload.clinical_description && controller.source) {
    controller.source.textContent = payload.clinical_description;
  }
}

/**
 * Soumet une demande ou une décision en conservant le document affiché.
 * @param {object} controller État mutable limité au transport du panneau.
 * @param {HTMLFormElement} form Formulaire progressif à transmettre.
 * @returns {Promise<void>}
 */
async function submitAssistantForm(controller, form) {
  const formData = new FormData(form);
  hidePollingInterruption(controller.panel);
  setFormBusy(form, true);
  let response;
  try {
    response = await fetchWithTimeout(form.action, {
      method: 'POST',
      body: formData,
      credentials: 'same-origin',
      headers: { Accept: 'application/json' },
    });
  } catch {
    setFormBusy(form, false);
    showRequestError(form, 'La demande n’a pas pu être transmise. Réessayez.');
    return;
  }
  const payload = await readJsonResponse(response);
  if (!response.ok) {
    setFormBusy(form, false);
    showRequestError(form, payload.message || 'La demande n’a pas pu être traitée.');
    return;
  }
  handleSuccessfulSubmit(controller, form, response, payload);
}

function applyPreset(panel, presetButton) {
  const form = presetButton.closest('.js-clinical-revision-form');
  const instructionField = form?.querySelector('.js-clinical-revision-instruction');
  const modeFields = form?.querySelectorAll('[data-clinical-assistance-mode]') || [];
  const matchingMode = Array.from(modeFields).find(
    (field) => field.value === presetButton.dataset.clinicalAssistanceKind,
  );
  if (!instructionField || !presetButton.dataset.clinicalRevisionPreset) {
    return;
  }
  instructionField.value = presetButton.dataset.clinicalRevisionPreset;
  if (matchingMode) {
    matchingMode.checked = true;
  }
  updateAssistanceMode(panel);
  instructionField.focus();
}

function handlePanelClick(controller, event) {
  if (!(event.target instanceof Element)) {
    return;
  }
  const presetButton = event.target.closest('.js-clinical-revision-preset');
  if (presetButton) {
    applyPreset(controller.panel, presetButton);
    return;
  }
  if (event.target.closest('.js-clinical-assistant-retry')) {
    hidePollingInterruption(controller.panel);
    controller.pollAttempt = 0;
    scheduleStatusCheck(controller);
  }
}

function handlePanelSubmit(controller, event) {
  const form = event.target;
  if (
    !(form instanceof HTMLFormElement) ||
    (!form.matches('.js-clinical-revision-form') &&
      !form.matches('.js-clinical-revision-action-form'))
  ) {
    return;
  }
  event.preventDefault();
  submitAssistantForm(controller, form);
}

/**
 * Branche le panneau, ses formulaires progressifs et le suivi d'une tâche précise.
 * @param {object} options Éléments et état initial fournis par la page.
 * @param {HTMLElement} options.panel Panneau latéral de l'assistant.
 * @param {HTMLElement|null} options.source Texte clinique pouvant être mis à jour.
 * @param {boolean} options.isTaskActive Indique si le serveur attend déjà une réponse.
 * @returns {void}
 */
export function initializeClinicalAssistant({ panel, source, isTaskActive }) {
  const controller = {
    panel,
    source,
    pollTimerId: null,
    pollAttempt: 0,
    statusUrl: panel.dataset.clinicalRevisionStatusUrl || '',
  };
  panel.addEventListener('click', (event) => handlePanelClick(controller, event));
  panel.addEventListener('change', () => updateAssistanceMode(panel));
  panel.addEventListener('submit', (event) => handlePanelSubmit(controller, event));
  window.addEventListener('pagehide', () => stopPolling(controller), { once: true });
  updateAssistanceMode(panel);
  if (isTaskActive && controller.statusUrl) {
    const requestForm = panel.querySelector('.js-clinical-revision-form');
    if (requestForm instanceof HTMLFormElement) {
      setFormBusy(requestForm, true);
    }
    removeActiveAssistantResponse(panel);
    scheduleStatusCheck(controller);
  }
}
