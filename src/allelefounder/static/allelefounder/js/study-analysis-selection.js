/* ============================================================
   study-analysis-selection.js
   Rôle : appliquer les besoins des analyses aux onglets de préparation.
   Pages concernées : contexte d’une étude.
   Accroches : js-analysis-selection, js-analysis-option,
   js-analysis-navigation-target, js-study-workflow-step,
   js-study-workflow-link.
   ============================================================ */

import {
  mergeAnalysisRequirements,
  parseSectionList,
  REQUIREMENT_LEVELS,
} from './analysis-requirements.js';

const analysisForm = document.querySelector('.js-analysis-selection');
const workflowSteps = [...document.querySelectorAll('.js-study-workflow-step')];
const navigationTarget = analysisForm?.querySelector('.js-analysis-navigation-target');
let isAnalysisFormDirty = false;

/* ── MISE À JOUR DU PARCOURS ───────────────────────────
   Le lien disparaît seulement pour une section non requise. Les sections
   facultatives restent utilisables et l’absence de choix ne bloque rien.
*/

function selectedAnalyses() {
  if (!analysisForm) {
    return [];
  }
  return [...analysisForm.querySelectorAll('.js-analysis-option')]
    .filter((option) => {
      const checkbox = option.control;
      return checkbox?.checked && !checkbox.disabled;
    })
    .map((option) => ({
      requiredSections: parseSectionList(option.dataset.requiredSections ?? ''),
      optionalSections: parseSectionList(option.dataset.optionalSections ?? ''),
    }));
}

/**
 * Rend un onglet cohérent avec son niveau de besoin calculé.
 * @param {HTMLElement} step Conteneur de l’onglet.
 * @param {string} level Niveau de besoin calculé.
 * @returns {void}
 */
function updateWorkflowStep(step, level) {
  const link = step.querySelector('.js-study-workflow-link');
  const status = step.querySelector('.js-study-workflow-status-label');
  if (!link || !status) {
    return;
  }

  step.dataset.requirementLevel = level;
  const isDisabled = level === REQUIREMENT_LEVELS.NOT_REQUIRED;
  if (isDisabled) {
    link.removeAttribute('href');
    link.setAttribute('aria-disabled', 'true');
    link.setAttribute('tabindex', '-1');
  } else {
    link.setAttribute('href', link.dataset.href);
    link.setAttribute('aria-disabled', 'false');
    link.removeAttribute('tabindex');
  }

  const baseStatus = link.dataset.baseStatusLabel;
  const displayedStatus =
    level === REQUIREMENT_LEVELS.OPTIONAL
      ? 'Facultatif'
      : level === REQUIREMENT_LEVELS.NOT_REQUIRED
        ? 'Non requis'
        : baseStatus;
  status.textContent = displayedStatus;
  const requirementLabel =
    level === REQUIREMENT_LEVELS.REQUIRED
      ? 'requis'
      : level === REQUIREMENT_LEVELS.OPTIONAL
        ? 'facultatif'
        : level === REQUIREMENT_LEVELS.NOT_REQUIRED
          ? 'non requis'
          : 'accessible';
  link.setAttribute(
    'aria-label',
    `${link.querySelector('.js-study-workflow-label')?.textContent} — ${requirementLabel}. État des données : ${baseStatus}`,
  );
}

function updateWorkflowRequirements() {
  const sectionSteps = workflowSteps.filter((step) => step.dataset.preparationSection);
  const sections = sectionSteps.map((step) => step.dataset.preparationSection);
  const requirements = mergeAnalysisRequirements(sections, selectedAnalyses());
  sectionSteps.forEach((step) => {
    updateWorkflowStep(step, requirements.get(step.dataset.preparationSection));
  });
}

/**
 * Enregistre le brouillon avant de quitter Contexte lorsque sa préparation a changé.
 * @param {MouseEvent} event Activation d’un onglet du parcours.
 * @returns {void}
 */
function handleWorkflowNavigation(event) {
  if (!analysisForm || !navigationTarget || !isAnalysisFormDirty) {
    return;
  }
  const link = event.currentTarget;
  const routeName = link.dataset.routeName;
  if (!routeName || link.getAttribute('aria-disabled') === 'true') {
    return;
  }
  event.preventDefault();
  navigationTarget.value = routeName;
  analysisForm.requestSubmit();
}

if (analysisForm) {
  analysisForm.querySelectorAll('.js-analysis-option').forEach((option) => {
    const checkbox = option.control;
    if (checkbox && option.dataset.engineAvailability === 'NOT_IMPLEMENTED') {
      checkbox.disabled = true;
      option.setAttribute('aria-disabled', 'true');
    }
  });
  analysisForm.addEventListener('change', () => {
    isAnalysisFormDirty = true;
    updateWorkflowRequirements();
  });
  workflowSteps.forEach((step) => {
    const link = step.querySelector('.js-study-workflow-link');
    link?.addEventListener('click', handleWorkflowNavigation);
  });
  updateWorkflowRequirements();
}
