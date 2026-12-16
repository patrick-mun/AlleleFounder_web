/* ============================================================
   clinical-revision-selection.js
   Rôle : valider une sélection destinée à la révision contextuelle.
   Pages concernées : aperçu clinique non publié.
   Accroches : aucune (module de calcul pur).
   ============================================================ */

/**
 * Identifie la raison empêchant de réviser une sélection.
 * @param {string} text Texte sélectionné dans la synthèse.
 * @param {number} maxLength Longueur maximale acceptée par le formulaire.
 * @returns {'empty'|'too-long'|null} Motif du refus, sinon null.
 */
export function getRevisionSelectionIssue(text, maxLength) {
  if (text.trim() === '') {
    return 'empty';
  }
  return text.length > maxLength ? 'too-long' : null;
}

/**
 * Libelle l'action principale selon le mode explicite choisi par le lecteur.
 * @param {string|undefined} mode Mode transmis par le formulaire.
 * @returns {string} Libellé de l'action sans ambiguïté sur son effet.
 */
export function getAssistanceSubmitLabel(mode) {
  return mode === 'REVISION' ? 'Préparer la révision' : 'Obtenir l’explication';
}

/**
 * Libelle l'attente sans laisser penser qu'une modification est déjà appliquée.
 * @param {string|undefined} mode Mode transmis par le formulaire.
 * @returns {string} Libellé temporaire affiché pendant le traitement.
 */
export function getAssistanceBusyLabel(mode) {
  return mode === 'REVISION' ? 'Préparation de la révision…' : 'Préparation de l’explication…';
}

/**
 * Distingue une attente asynchrone d'une réponse prête à afficher.
 * @param {number} status Code HTTP reçu du serveur.
 * @returns {'wait'|'render'} Action d'interface attendue.
 */
export function resolveAssistantResponseAction(status) {
  return status === 202 ? 'wait' : 'render';
}

/**
 * Retire une confirmation précédente lorsqu'une nouvelle demande démarre.
 * @param {boolean} isRequestForm Indique si le formulaire lance une demande IA.
 * @param {number} status Code HTTP reçu après la soumission.
 * @returns {boolean} true lorsque la confirmation précédente est obsolète.
 */
export function shouldClearAssistantNotice(isRequestForm, status) {
  return isRequestForm && resolveAssistantResponseAction(status) === 'wait';
}

/**
 * Indique si une sélection explicite ouvre un nouveau fil d'assistance.
 * @param {{text: string, start: number, end: number}} current Sélection déjà affichée.
 * @param {{text: string, start: number, end: number}} next Nouvelle sélection contrôlée.
 * @returns {boolean} true lorsque le fil précédent doit être effacé.
 */
export function hasRevisionSelectionChanged(current, next) {
  return current.text !== next.text || current.start !== next.start || current.end !== next.end;
}

/**
 * Protège une réponse en cours ou une proposition qui attend encore une décision humaine.
 * @param {boolean} isBusy Indique qu'une génération asynchrone est en cours.
 * @param {boolean} hasPendingDecision Indique qu'une révision doit être appliquée ou écartée.
 * @returns {'busy'|'pending-decision'|null} Motif empêchant le remplacement, sinon null.
 */
export function getRevisionSelectionReplacementIssue(isBusy, hasPendingDecision) {
  if (isBusy) {
    return 'busy';
  }
  return hasPendingDecision ? 'pending-decision' : null;
}

/**
 * Décide si le déclencheur ignore le clic ou rouvre l'assistant avec son état sûr.
 * @param {boolean} hasSelection Indique qu'un passage textuel est encore sélectionné.
 * @param {boolean} isSelectionPrepared Indique que ce passage a remplacé le contexte courant.
 * @returns {'ignore'|'open-current'|'open-updated'} Action attendue du déclencheur.
 */
export function resolveRevisionCaptureAction(hasSelection, isSelectionPrepared) {
  if (!hasSelection) {
    return 'ignore';
  }
  return isSelectionPrepared ? 'open-updated' : 'open-current';
}

/**
 * Place l'action près de la fin de la sélection sans la sortir de la fenêtre.
 * @param {{left: number, right: number, top: number, bottom: number}} selectionRect Rectangle sélectionné.
 * @param {{width: number, height: number}} triggerSize Dimensions de l'action.
 * @param {{width: number, height: number}} viewportSize Dimensions de la fenêtre.
 * @param {number} gap Espace voulu entre le passage et l'action.
 * @returns {{x: number, y: number}} Coordonnées fixes contenues dans la fenêtre.
 */
export function resolveRevisionTriggerPosition(selectionRect, triggerSize, viewportSize, gap) {
  const maxX = Math.max(gap, viewportSize.width - triggerSize.width - gap);
  const x = Math.min(Math.max(selectionRect.right - triggerSize.width, gap), maxX);
  const belowY = selectionRect.bottom + gap;
  const aboveY = selectionRect.top - triggerSize.height - gap;
  const preferredY = belowY + triggerSize.height <= viewportSize.height - gap ? belowY : aboveY;
  const maxY = Math.max(gap, viewportSize.height - triggerSize.height - gap);
  const y = Math.min(Math.max(preferredY, gap), maxY);
  return { x, y };
}

/**
 * Borne le panneau à la hauteur réellement visible de la zone de travail.
 * @param {number} boundaryBottom Position de la limite basse visible de la zone de travail.
 * @param {number} panelTop Position verticale visible du haut du panneau.
 * @param {number} gap Espace conservé au-dessus et au-dessous du panneau.
 * @returns {number} Hauteur maximale non négative du panneau.
 */
export function resolveAssistantPanelHeight(boundaryBottom, panelTop, gap) {
  return Math.max(0, boundaryBottom - Math.max(panelTop, gap) - gap);
}
