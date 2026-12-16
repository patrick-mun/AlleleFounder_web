/* ============================================================
   clinical-task-monitor.js
   Rôle : suivre les tâches documentaires puis actualiser leur résultat.
   Pages concernées : contexte d’une étude.
   Accroches : data-clinical-task-status-url, data-clinical-task-monitor-message.
   ============================================================ */

import { buildPagePositionKey, parsePagePosition, resolvePagePosition } from './page-position.js';

const POLL_INTERVAL_MS = 2000;
const REQUEST_TIMEOUT_MS = 10000;
const MAX_POLL_ATTEMPTS = 150;

const taskMonitor = document.querySelector('[data-clinical-task-active="true"]');
const taskForm = document.querySelector('[data-clinical-task-status-url]');
const pageScrollContainer = document.querySelector('[data-page-scroll-container]');

let pollTimerId = null;
let requestController = null;
let isMonitoringStopped = false;

/* ── POSITION DE TRAVAIL ─────────────────────────────────────
   La soumission puis la fin de tâche rechargent la page. La position
   conservée évite de renvoyer l’utilisateur au début du formulaire.
   ──────────────────────────────────────────────────────────── */

function savePagePosition() {
  try {
    const storageKey = buildPagePositionKey(window.location.pathname);
    const pagePosition = resolvePagePosition(window.scrollY, pageScrollContainer?.scrollTop ?? 0);
    window.sessionStorage.setItem(storageKey, String(Math.round(pagePosition)));
  } catch {
    // Le suivi reste fonctionnel lorsque le stockage de session est indisponible.
  }
}

function restorePagePosition() {
  const storageKey = buildPagePositionKey(window.location.pathname);
  let storedPosition = null;
  try {
    storedPosition = window.sessionStorage.getItem(storageKey);
    window.sessionStorage.removeItem(storageKey);
  } catch {
    // Le navigateur peut interdire le stockage sans empêcher le rendu de la page.
  }
  const pagePosition = parsePagePosition(storedPosition);
  if (pagePosition === null) {
    return;
  }
  window.addEventListener(
    'load',
    () => {
      window.scrollTo(0, pagePosition);
      pageScrollContainer?.scrollTo(0, pagePosition);
    },
    { once: true },
  );
}

function handleTaskFormSubmit(event) {
  const action = event.submitter?.value;
  if (
    action === 'search' ||
    action === 'generate' ||
    action === 'revise' ||
    action === 'apply' ||
    action === 'dismiss'
  ) {
    savePagePosition();
  }
}

/**
 * Arrête les temporisations et la requête encore active.
 * @param {HTMLElement} monitor Élément portant l’état de suivi.
 * @param {boolean} shouldShowMessage Indique si l’interruption doit être signalée.
 * @returns {void}
 */
function stopMonitoring(monitor, shouldShowMessage) {
  isMonitoringStopped = true;
  if (pollTimerId !== null) {
    window.clearTimeout(pollTimerId);
    pollTimerId = null;
  }
  requestController?.abort();
  requestController = null;

  if (!shouldShowMessage) {
    return;
  }
  monitor.removeAttribute('aria-busy');
  const message = monitor.querySelector('[data-clinical-task-monitor-message]');
  if (message) {
    message.hidden = false;
  }
}

/**
 * Lit le statut de la tâche avec un délai réseau borné.
 * @param {HTMLElement} monitor Élément portant l’URL interne de suivi.
 * @returns {Promise<boolean|null>} État actif, ou null si le contrôle échoue.
 */
async function fetchTaskStatus(monitor) {
  requestController = new AbortController();
  const timeoutId = window.setTimeout(() => requestController?.abort(), REQUEST_TIMEOUT_MS);

  try {
    const response = await fetch(monitor.dataset.clinicalTaskStatusUrl, {
      cache: 'no-store',
      credentials: 'same-origin',
      headers: { Accept: 'application/json' },
      signal: requestController.signal,
    });
    if (!response.ok) {
      return null;
    }
    const payload = await response.json();
    return typeof payload.has_active_tasks === 'boolean' ? payload.has_active_tasks : null;
  } catch {
    return null;
  } finally {
    window.clearTimeout(timeoutId);
    requestController = null;
  }
}

/**
 * Programme le prochain contrôle sans créer de requêtes concurrentes.
 * @param {HTMLElement} monitor Élément portant l’URL interne de suivi.
 * @param {number} attempt Nombre de contrôles déjà effectués.
 * @returns {void}
 */
function scheduleTaskStatusCheck(monitor, attempt) {
  pollTimerId = window.setTimeout(() => checkTaskStatus(monitor, attempt), POLL_INTERVAL_MS);
}

/**
 * Interroge le statut tenanté et recharge une fois le traitement terminé.
 * @param {HTMLElement} monitor Élément portant l’URL interne de suivi.
 * @param {number} attempt Nombre de contrôles déjà effectués.
 * @returns {Promise<void>}
 */
async function checkTaskStatus(monitor, attempt) {
  if (attempt >= MAX_POLL_ATTEMPTS) {
    stopMonitoring(monitor, true);
    return;
  }

  const hasActiveTasks = await fetchTaskStatus(monitor);
  if (isMonitoringStopped) {
    return;
  }

  if (hasActiveTasks === false) {
    isMonitoringStopped = true;
    savePagePosition();
    window.location.reload();
    return;
  }
  if (hasActiveTasks === null) {
    monitor.setAttribute('data-task-poll-state', 'retrying');
  } else {
    monitor.removeAttribute('data-task-poll-state');
  }
  scheduleTaskStatusCheck(monitor, attempt + 1);
}

restorePagePosition();

if (taskForm) {
  taskForm.addEventListener('submit', handleTaskFormSubmit);
}

if (taskMonitor) {
  window.addEventListener('pagehide', () => stopMonitoring(taskMonitor, false), { once: true });
  scheduleTaskStatusCheck(taskMonitor, 0);
}
