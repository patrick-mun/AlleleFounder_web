# Continuité de session — AlleleFounder Web

**Mise à jour :** 9 décembre 2026

## État courant

- Branche de travail : `feature/lot-7-engine-integration`.
- Les lots 1 à 6 sont décrits comme livrés dans le plan de développement ; le
  lot 6 utilise encore un adaptateur moteur simulé.
- L’audit fonctionnel a conclu que le parcours actuel ne produit pas encore
  toutes les données, références, décisions et approbations nécessaires à une
  exécution scientifique complète.
- Le plan de référence est `docs/audit_corrections_plan.md`.
- Le lot 7 réel est bloqué jusqu’à la clôture des corrections 1 à 8 sur des
  données exclusivement synthétiques.

## Décisions actives

- Séparer personne, échantillon biologique, référence externe de laboratoire,
  fichier source et affectation fichier–échantillon.
- Conserver le nom original et l’empreinte d’un fichier, sans utiliser son nom
  comme identité. Toute correspondance automatique reste une proposition à
  confirmer.
- Offrir le téléversement depuis une fiche d’échantillon et le téléversement
  groupé ; les deux parcours utilisent le même service de rapprochement.
- Représenter les témoins locaux par des échantillons et groupes analytiques
  explicites. Ne pas les confondre avec les panels externes versionnés.
- Séparer le `StudySnapshot` des données du `ResolvedAnalysisPlan`, lequel
  combine profil publié, références approuvées et release moteur qualifiée.
- Créer un nouveau plan et un nouveau run pour toute décision KING/PCA ; ne
  jamais modifier la configuration d’un run existant.

## Documentation mise à jour

- `docs/audit_corrections_plan.md` : parcours cible et corrections 1 à 11.
- `docs/domain_model.md` : modèle cible et compatibilité avec les objets
  actuellement migrés.
- `docs/engine_integration.md` : séparation snapshot/plan et contrat de
  lancement cible.
- `docs/development_plan.md` : corrections 1 à 8 préalables au lot 7.
- `docs/architecture.md`, `docs/decisions.md`, `docs/ui_delivery_plan.md`,
  `docs/README.md` et `README.md` : références et parcours alignés.

## Validations effectuées

- `git diff --check` réussi.
- Liens Markdown relatifs de `README.md` et `docs/*.md` vérifiés.
- Aucun test Django lancé : le lot courant est exclusivement documentaire.
- Aucun fichier du dépôt `Effet_fondateur2` n’a été modifié.
- Aucun commit n’a été créé.

## Blocages

- Aucun blocage pour commencer la préparation technique de la correction 1.
- Les données réelles restent interdites jusqu’à la clôture de la porte de
  sécurité institutionnelle.

## Prochaine action

Préparer la correction 1 sans modifier le moteur : inventorier les migrations,
contraintes et tests actuels de `Individual`, `IndividualSource`, snapshots et
runs ; définir la migration compatible vers `BiologicalSample` et
`SampleSourceAssignment`, puis ajouter les tests de lecture des objets
historiques avant toute modification fonctionnelle de l’interface.
