/* ============================================================
   page-position.js
   Rôle : construire et valider l’état de position conservé entre deux pages.
   Pages concernées : contexte d’une étude.
   Accroches : aucune (module de calcul pur).
   ============================================================ */

const PAGE_POSITION_PREFIX = 'allelefounder:page-position:';

/**
 * Construit une clé isolée par chemin de page.
 * @param {string} pathname Chemin courant sans domaine.
 * @returns {string} Clé destinée au stockage de session.
 */
export function buildPagePositionKey(pathname) {
  return `${PAGE_POSITION_PREFIX}${pathname}`;
}

/**
 * Valide une position relue depuis le stockage du navigateur.
 * @param {string|null} value Valeur brute conservée pendant le rechargement.
 * @returns {number|null} Position verticale utilisable, sinon null.
 */
export function parsePagePosition(value) {
  if (value === null || value.trim() === '') {
    return null;
  }
  const position = Number(value);
  return Number.isFinite(position) && position >= 0 ? position : null;
}

/**
 * Retient la position du conteneur qui défile selon la largeur d'affichage.
 * @param {number} windowPosition Position verticale de la fenêtre.
 * @param {number} workspacePosition Position verticale de la zone de travail.
 * @returns {number} Position verticale à conserver.
 */
export function resolvePagePosition(windowPosition, workspacePosition) {
  return Math.max(windowPosition, workspacePosition);
}
