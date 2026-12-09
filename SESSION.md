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
- Les corrections 1 et 2 sont implémentées localement : `BiologicalSample`
  existe en parallèle de `Individual.sample_id`, la migration réversible crée
  un échantillon principal actif pour chaque individu historique, et les
  services garantissent désormais cet échantillon pour chaque nouvel individu.
- `SampleExternalIdentifier` conserve les références de laboratoire typées,
  leur émetteur et leur auteur. L’étape 3 permet de les saisir sans fichier ; le
  téléversement ACPA depuis la fiche est devenu facultatif.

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
- Migration ciblée aller/retour réussie sur PostgreSQL avec conservation de
  `IndividualSource`, `StudySnapshot`, `SnapshotSource` et `AnalysisRun`.
- 8 tests ciblés des modèles et migrations `studies` réussis.
- 68 tests des applications `studies`, `evidence`, `snapshots` et `analyses`
  réussis.
- 27 tests ciblés des modèles et services concernés par la correction 2
  réussis.
- 4 tests HTTP `evidence` réussis, dont la création d’un échantillon et de sa
  référence de laboratoire sans fichier.
- 74 tests des applications `studies`, `evidence`, `snapshots` et `analyses`
  réussis après la correction 2.
- Suite complète de 142 tests réussie sur PostgreSQL.
- Ruff et les contrôles HTML/CSS/JavaScript (`npm run lint:web`) réussis.
- `manage.py check` réussi sans anomalie.
- `makemigrations --check --dry-run` ne détecte aucun changement manquant.
- Aucun fichier du dépôt `Effet_fondateur2` n’a été modifié.
- Les corrections 1 et 2 sont enregistrées dans le commit `2052d59` et
  poussées sur `origin/feature/lot-7-engine-integration`.

## Blocages

- Aucun blocage technique identifié pour commencer la correction 3.
- Les données réelles restent interdites jusqu’à la clôture de la porte de
  sécurité institutionnelle.

## Prochaine action

Commencer la correction 3 sans modifier le moteur : créer
`SampleSourceAssignment`, conserver l’historique, ajouter le téléversement
groupé et mettre en place le rapprochement explicite fichier–échantillon sans
déduction silencieuse depuis le nom du fichier.
