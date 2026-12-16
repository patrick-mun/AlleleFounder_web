/* ============================================================
   analysis-requirements.js
   Rôle : fusionner les besoins des analyses sélectionnées.
   Pages concernées : contexte d’une étude.
   Accroches : aucune (module de calcul pur).
   ============================================================ */

export const REQUIREMENT_LEVELS = Object.freeze({
  REQUIRED: 'REQUIRED',
  OPTIONAL: 'OPTIONAL',
  NOT_REQUIRED: 'NOT_REQUIRED',
  UNRESTRICTED: 'UNRESTRICTED',
});

/**
 * Convertit une liste compacte de sections en ensemble.
 * @param {string} value Liste séparée par des virgules.
 * @returns {Set<string>} Sections non vides.
 */
export function parseSectionList(value) {
  return new Set(
    value
      .split(',')
      .map((section) => section.trim())
      .filter(Boolean),
  );
}

/**
 * Fusionne les besoins avec la priorité requis, facultatif, puis non requis.
 * Une sélection vide laisse tout le parcours accessible.
 * @param {string[]} sections Sections du parcours à qualifier.
 * @param {{requiredSections: Set<string>, optionalSections: Set<string>}[]} analyses Analyses retenues.
 * @returns {Map<string, string>} Niveau calculé par section.
 */
export function mergeAnalysisRequirements(sections, analyses) {
  const requirements = new Map();
  if (analyses.length === 0) {
    sections.forEach((section) => requirements.set(section, REQUIREMENT_LEVELS.UNRESTRICTED));
    return requirements;
  }

  const requiredSections = new Set();
  const optionalSections = new Set();
  analyses.forEach((analysis) => {
    analysis.requiredSections.forEach((section) => requiredSections.add(section));
    analysis.optionalSections.forEach((section) => optionalSections.add(section));
  });

  sections.forEach((section) => {
    if (requiredSections.has(section)) {
      requirements.set(section, REQUIREMENT_LEVELS.REQUIRED);
    } else if (optionalSections.has(section)) {
      requirements.set(section, REQUIREMENT_LEVELS.OPTIONAL);
    } else {
      requirements.set(section, REQUIREMENT_LEVELS.NOT_REQUIRED);
    }
  });
  return requirements;
}
