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
- Les corrections 1 à 8 sont implémentées localement : `BiologicalSample`
  existe en parallèle de `Individual.sample_id`, la migration réversible crée
  un échantillon principal actif pour chaque individu historique, et les
  services garantissent désormais cet échantillon pour chaque nouvel individu.
- `SampleExternalIdentifier` conserve les références de laboratoire typées,
  leur émetteur et leur auteur. L’étape 3 permet de les saisir sans fichier ; le
  téléversement ACPA depuis la fiche est devenu facultatif.
- `SampleSourceAssignment` porte désormais les états non associé, à confirmer,
  confirmé et conflit. Le dépôt individuel et le dépôt multiple utilisent le
  même rapprochement ; seule une confirmation humaine crée le pont historique
  `IndividualSource` utilisable par les preuves et snapshots actuels.
- Les doublons de contenu et références externes ambiguës deviennent des
  conflits. Les remplacements et désactivations restent datés, attribués et
  reliés à l’affectation précédente. Une référence externe exacte ne produit
  qu’une proposition ; le `sample_id`, le statut clinique, le groupe et le
  génotype ne participent pas au rapprochement.
- `AnalyticalGroup` et `GroupMembership` portent désormais les rôles étudié,
  témoin indépendant, descriptif et exclu dans des versions brouillon,
  approuvée ou remplacée. Une version approuvée est immuable et seule
  l’approbation de sa remplaçante la rend historique.
- L’import CSV borné de témoins synthétiques crée une famille unitaire, un
  individu et son échantillon par ligne. Les colonnes cliniques et de génotype
  sont refusées. `control_group_labels` provient uniquement des groupes témoins
  approuvés ; aucun rôle n’est déduit du statut clinique ou du génotype.
- `SourceFile` suit désormais les étapes `UPLOADED`, `STORAGE_VERIFIED`,
  `SECURITY_SCANNED`, `FORMAT_RECOGNIZED`, `CONTENT_PARSED`,
  `SAMPLE_CONSISTENT` et `ACCEPTED_FOR_SNAPSHOT`. Les événements append-only
  conservent uniquement des diagnostics sûrs, sans appel génétique.
- La qualification relit l’empreinte, reconnaît le contrat public ChAS ACPA et
  exige une affectation confirmée. Une extension seule ne valide jamais le
  format et le contenu ne sert jamais à identifier silencieusement l’échantillon.
- Les nouveaux snapshots sont compilés depuis les `SampleSourceAssignment`
  confirmées et acceptées. Leur bundle contient une matérialisation UTF-8
  tabulée réservée au worker ; le manifest lie empreintes originale et
  matérialisée. `IndividualSource` et les gels historiques restent inchangés.
- `AnalysisProfileVersion` publie désormais une configuration de base, un
  graphe fermé et acyclique, les assemblages compatibles et une liste blanche
  de paramètres analyste typés et bornés. Toute autre section ou option est
  refusée par le résolveur synthétique.
- `EngineRelease` conserve paquet, révision Git complète, digest OCI, empreinte
  des schémas publics, adaptateur et inventaire des outils. Une qualification
  exige une compatibilité explicite profil–release–assemblage. Les versions
  publiées ou qualifiées sont immuables et leur retrait reste non destructif.
- Le catalogue est visible depuis l’espace Analyses et administrable depuis le
  tableau de bord plateforme. Aucun profil ou moteur réel n’est prépublié, et
  les runs simulés historiques restent liés directement à leur snapshot.
- `ReferenceAssetVersion` suit un cycle brouillon, qualifié, publié et retiré.
  Son manifest fige usage, assemblage, population, liste d’échantillons,
  licence, fichiers, tailles, SHA-256 et emplacements logiques. La publication
  exige une compatibilité exacte vers un triplet profil–release–assemblage.
- Le catalogue analyste ne propose une référence qu’après sélection d’un
  triplet compatible. La résolution canonique conserve les empreintes et clés
  logiques sans URL ni chemin d’infrastructure. Aucun panel réel n’est chargé
  ou prépublié.
- `ResolvedAnalysisPlan` combine désormais un snapshot approuvé, un profil
  publié, une release qualifiée, les options autorisées et des références
  compatibles. Il conserve la configuration finale compatible YAML, le
  manifest de références et les empreintes exactes de toutes ses entrées.
- Les décisions sur le registre, les affectations, les groupes et le plan
  complet sont immuables et ordonnées. Un autre relecteur doit approuver les
  trois premières empreintes avant le plan ; l’auteur ne peut pas s’auto-
  approuver et un refus impose un nouveau candidat.
- Tout nouveau run exige un plan approuvé et conserve sa provenance profil,
  release, configuration et snapshot. `AnalysisRun.resolved_plan` reste nul
  pour les runs historiques, qui ne sont ni réécrits ni synthétiquement liés.
- La page de connexion reprend désormais la direction graphique validée :
  volumes circulaires verts, titre institutionnel, formulaire lisible et
  animation d’entrée courte déclenchée depuis le bouton de l’accueil. Un accès
  direct à la connexion affiche immédiatement l’état final.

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
- Limiter l’introduction animée à la transition accueil–connexion, la désactiver
  lorsque l’utilisateur réduit les mouvements et préserver tous les parcours
  django-allauth existants.

## Documentation mise à jour

- `docs/audit_corrections_plan.md` : parcours cible et corrections 1 à 11.
- `docs/domain_model.md` : modèle cible et compatibilité avec les objets
  actuellement migrés.
- `docs/decisions.md`, `docs/development_plan.md`, le guide Sources et le
  `README.md` décrivent le rapprochement, la qualification ACPA et la
  matérialisation des nouveaux snapshots.
- `docs/engine_integration.md` : séparation snapshot/plan et contrat de
  lancement implémenté, dont les décisions humaines et la résolution
  empreintée des références externes.
- `docs/development_plan.md` : corrections 1 à 8 préalables au lot 7.
- `docs/architecture.md`, `docs/decisions.md`, `docs/ui_delivery_plan.md`,
  `docs/README.md` et `README.md` : références et parcours alignés.
- `docs/conventions-profile.md` : classes Django dynamiques de la page de
  connexion documentées pour le contrôle des styles inutilisés.
- `docs/ui/login-page-proposal.png` : proposition graphique de référence
  enregistrée avec le lot d’interface.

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
- Migration `evidence.0005_samplesourceassignment` testée en aller/retour avec
  conservation de `IndividualSource` et `SnapshotSource`.
- 80 tests ciblés `studies`, `evidence`, `snapshots` et `analyses` réussis après
  la correction 3.
- Suite complète de 147 tests réussie sur PostgreSQL après la correction 3.
- Ruff et les contrôles HTML/CSS/JavaScript (`npm run lint:web`) réussis.
- `manage.py check` réussi sans anomalie.
- `makemigrations --check --dry-run` ne détecte aucun changement manquant.
- Aucun fichier du dépôt `Effet_fondateur2` n’a été modifié pendant cette
  session ; ses changements locaux existants ont été laissés intacts.
- L’aperçu local Compose a été reconstruit depuis l’arbre de travail, les
  migrations `studies.0003`, `studies.0004`, `evidence.0005` et
  `studies.0005` ont été appliquées, et les parcours de rapprochement et de
  groupes analytiques répondent sur le serveur local.
- 103 tests ciblés des applications `studies`, `evidence`, `snapshots`,
  `analyses` et `guides` réussis après la correction 4.
- Suite complète de 157 tests réussie sur PostgreSQL après la correction 4.
- Migration `studies.0005_analytical_groups` testée en aller/retour sans
  inférer de rôle depuis `group_label` ou le statut clinique et sans modifier
  les snapshots historiques.
- 51 tests ciblés `evidence` et `snapshots` réussis après la correction 5.
- Suite complète de 162 tests réussie sur PostgreSQL après la correction 5.
- Migrations `evidence.0006_source_qualification` et
  `snapshots.0002_materialized_sources` testées, y compris en retour arrière,
  avec conservation des snapshots historiques.
- Golden content synthétique, empreintes originale et matérialisée,
  altérations des deux stockages, diagnostics sûrs et isolation
  organisationnelle sont couverts.
- `git diff --check`, Ruff format/check, `manage.py check`,
  `makemigrations --check --dry-run` et `npm run lint:web` réussis après la
  correction 5.
- Les images Compose `web` et `worker` ont été reconstruites, les migrations
  `evidence.0006` et `snapshots.0002` ont été appliquées et la readiness locale
  répond sur `http://127.0.0.1:8000`.
- Migration `analyses.0002_analysis_catalog` testée en aller/retour avec
  conservation des `AnalysisRun` historiques.
- 21 tests ciblés du catalogue, de sa migration et de son guide réussis ; les
  graphes incomplets ou cycliques, options interdites, bornes, compatibilités,
  retraits, empreintes et affichages sont couverts.
- Suite complète de 170 tests réussie sur PostgreSQL après la correction 6.
- Ruff format/check, `manage.py check`,
  `makemigrations --check --dry-run`, `npm run lint:web` et
  `git diff --check` réussis après la correction 6.
- Les images Compose `web` et `worker` ont été reconstruites avec la correction
  6, `analyses.0002` a été appliquée et la readiness locale répond sur
  `http://127.0.0.1:8000`.
- Migration `analyses.0003_reference_asset_catalog` testée en aller/retour avec
  conservation des `AnalysisRun` historiques.
- 55 tests ciblés du catalogue, de sa migration, des vues et des guides
  réussis après la correction 7.
- Suite complète de 176 tests réussie sur PostgreSQL après la correction 7.
- Ruff format/check, `manage.py check`,
  `makemigrations --check --dry-run` et `npm run lint:web` réussis après la
  correction 7. Le contrôle web ne relève aucune erreur, aucun avertissement
  et aucune classe inutilisée.
- Les images Compose `web` et `worker` ont été reconstruites avec la correction
  7, `analyses.0003` a été appliquée et la readiness locale répond sur
  `http://127.0.0.1:8000`.
- Migration `analyses.0004_resolved_analysis_plan` testée en aller/retour avec
  conservation des `AnalysisRun` historiques et `resolved_plan` laissé nul.
- 64 tests ciblés des analyses, snapshots et guides réussis après la correction
  8 ; ordre des décisions, séparation des tâches, refus, contrats retirés,
  lancement et isolation organisationnelle sont couverts.
- Suite complète de 183 tests réussie sur PostgreSQL après la correction 8.
- Ruff format/check, `manage.py check`,
  `makemigrations --check --dry-run` et `npm run lint:web` réussis après la
  correction 8. Le contrôle web ne relève aucune erreur, aucun avertissement
  et aucune classe inutilisée.
- Les images Compose `web` et `worker` ont été reconstruites avec la correction
  8, `analyses.0004` a été appliquée et la readiness locale répond sur
  `http://127.0.0.1:8000`.
- Les corrections 1 et 2 sont enregistrées dans le commit `2052d59` et
  poussées sur `origin/feature/lot-7-engine-integration`.
- Les corrections 3 à 5 sont enregistrées sur la branche
  `feature/lot-7-engine-integration` et publiées sur `origin`.
- Les corrections 6 à 8 sont implémentées et validées ; leur état
  d’intégration est tracé par l’historique Git de la branche.
- 43 tests ciblés des parcours de compte et des aides réussis après
  l’adaptation de la connexion.
- Suite complète de 184 tests réussie sur PostgreSQL après l’adaptation de la
  connexion.
- Le rendu final a été relu dans Chrome en format ordinateur ; le repli étroit
  a été contrôlé sans engager la refonte responsive.
- L’image Compose du service `web` a été reconstruite depuis l’arbre de travail
  et le nouveau rendu, le lien d’introduction et `login.css` ont été vérifiés
  sur `http://127.0.0.1:8000`.
- La chute des cercles dure désormais 2,4 secondes. Les impacts des deux
  volumes supérieurs sont alignés sur le bord bas du panneau avant une remontée
  amortie ; le formulaire apparaît après leur stabilisation. L’image Compose
  `web` a été reconstruite avec ce réglage.
- Le bandeau supérieur est masqué sur la seule page de connexion afin que la
  composition circulaire occupe directement le cadre ; les autres écrans
  django-allauth conservent leur en-tête.
- Le grand cercle affiche uniquement « ALLELEFOUNDER », agrandi et centré
  optiquement dans sa partie visible ; le sous-titre élargi est centré en
  italique.
- Le petit cercle latéral se prolonge sous la colonne de connexion, dont la
  surface légèrement translucide préserve la lisibilité du formulaire.
- La fenêtre de connexion et son rappel de sécurité sont centrés comme un seul
  ensemble dans la page, avec conservation du défilement en hauteur réduite.
- L’accès au guide depuis la connexion est représenté par un livre ouvert avec
  un libellé accessible et conserve la route d’aide existante.
- `git diff --check`, Ruff format/check, `manage.py check`,
  `makemigrations --check --dry-run` et `npm run lint:web` réussis pour ce lot
  d’interface. Le contrôle web ne relève aucune erreur, aucun avertissement et
  aucune classe inutilisée.

## Blocages

- Les corrections fonctionnelles 1 à 8 sont closes sur données synthétiques.
- Le raccordement moteur réel reste interdit tant que les contrats de la
  correction 9 et les portes de sécurité institutionnelles ne sont pas
  explicitement validés.
- Les données réelles restent interdites jusqu’à la clôture de la porte de
  sécurité institutionnelle.

## Prochaine action

Faire valider la page de connexion et son animation, puis décliner par petits
lots la même hiérarchie visuelle sur l’accueil, le tableau de bord et la
navigation. Proposer les adaptations avant d’ouvrir le travail responsive. Le
raccordement scientifique réel reste hors périmètre.
