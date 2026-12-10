# Continuité de session — AlleleFounder Web

**Mise à jour :** 10 décembre 2026

## État courant

- Branche de travail : `feature/login-interface-refresh`.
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
- La vérification en deux étapes réutilise désormais cette composition dans un
  état entièrement statique, avec une palette inversée sur la partie gauche :
  fond vert et volumes clairs. Le champ de code, WebAuthn, l’annulation et
  l’aide conservent les routes et contrats django-allauth existants.
- Le tableau de bord d’organisation adopte une hiérarchie opérationnelle :
  en-tête compact, indicateurs circulaires, avancement horizontal des études et
  activité récente structurée. Chaque étude affiche les huit étapes persistées,
  le nombre d’étapes documentées et la prochaine action disponible. Cette
  synthèse ne produit ni pourcentage scientifique ni conclusion automatique ;
  le libellé de développement « lot 8 » a été retiré de la navigation.
- La navigation authentifiée occupe désormais toute la hauteur depuis le haut
  de la fenêtre. Le logo AlleleFounder ouvre la colonne et le bandeau vert
  supérieur a été supprimé. Le titre de bienvenue du tableau de bord est
  ramené à une taille fixe de 2 rem. Sur ordinateur, la navigation et le pied
  de page restent fixes tandis que seule la zone de travail à droite défile ;
  le petit écran conserve un défilement de page unique.
- La colonne de navigation reprend le vert du bouton principal. La marque et
  les actions restent blanches. L’état actif et le survol utilisent un fond
  vert clair avec un texte vert foncé ; l’état actif est en plus signalé par
  un liseré vert profond. Sur ordinateur, les entrées occupent toute la largeur
  de la colonne afin de former des bandeaux continus. Le contexte de
  l’établissement est placé en bas, au-dessus de la déconnexion ; des
  séparateurs vert clair à relief discret structurent la marque, la navigation,
  l’établissement et la sortie. La marque est calibrée pour rester lisible sur
  une seule ligne dans la largeur de la colonne. L’accès au compte est regroupé
  avec le contexte établissement et l’action de changement porte le libellé
  « Changer d’utilisateur ». La rubrique « Équipe » est retirée de la
  navigation ; la liste des membres, les invitations et la gestion des rôles
  sont regroupées dans « Compte ». Son ancienne URL redirige vers cette page.
  Les rubriques principales sont accompagnées d’icônes SVG monochromes qui
  suivent leurs états de couleur ; l’aide est représentée uniquement par un
  livre ouvert avec un libellé conservé pour les technologies d’assistance.
  La colonne et le contenu s’arrêtent au-dessus du pied de page, qui occupe
  toute la largeur de la fenêtre.
- La piste « noyau fondateur » est retenue pour l’identité visuelle. Le logo
  horizontal, sa variante claire et son monogramme compact sont disponibles
  sous les ressources statiques de marque. Le logo est intégré aux cadres
  public, authentifié et d’authentification ; le monogramme SVG sert de favicon
  commun. Un relief SVG discret apporte volume, lumière et ombrage au noyau,
  aux satellites, au monogramme réduit et au point d’accent sans modifier la
  palette. Les autres pistes restent sous `docs/ui/logo-proposals/` comme
  historique de conception.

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
- Réutiliser la composition de marque et l’accès au manuel sur les écrans
  d’authentification suivants, sans répéter l’animation de connexion.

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
- `docs/ui/visual-guidelines.md` : charte graphique validée, identité de marque,
  palette, typographie, composants, accessibilité et règles d’évolution.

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
- 61 tests ciblés des comptes et des guides réussis après l’harmonisation de la
  vérification en deux étapes. Ruff format/check, `manage.py check`,
  `makemigrations --check --dry-run`, `npm run lint:web` et `git diff --check`
  sont verts. Le module WebAuthn externe a été relu manuellement, car le dépôt
  ne dispose pas encore de Node 20 ni d’ESLint.
- Le test de rendu ciblé de la vérification en deux étapes reste vert après
  l’inversion de sa palette. `npm run lint:web` et `git diff --check` sont
  verts, le bouton technique WebAuthn masqué ne déborde plus dans l’interface
  et l’aperçu Compose a été reconstruit.
- Le bouton de connexion par clé d’accès utilise désormais l’identifiant
  `passkey_login` attendu par django-allauth. Un test de rendu protège le lien
  entre le bouton, le formulaire technique et la configuration WebAuthn ; le
  contrôle Django, les migrations, le lint web et l’aperçu Compose sont verts.
- Deux tests de rendu ciblés couvrent le raccordement WebAuthn et la nouvelle
  synthèse du tableau de bord. Ruff, Django check, le contrôle des migrations,
  `npm run lint:web` et `git diff --check` sont verts ; l’aperçu Compose a été
  reconstruit avec `dashboard.css`.
- Les critères d’avancement du tableau de bord sont tenantés et fondés sur des
  données persistées : cible validée, individus, groupes approuvés, sources
  confirmées et qualifiées, preuves actives, instantané candidat puis approuvé.
  Trois tests ciblés couvrent le rendu, la première étape et l’isolation entre
  organisations. La suite complète de 188 tests réussit sur PostgreSQL ; Ruff,
  Django check, le contrôle des migrations, `npm run lint:web` et
  `git diff --check` sont verts.
- Après finalisation de la navigation, du tableau de bord, de la marque et de
  la charte graphique, la suite complète de 188 tests réussit sur PostgreSQL.
  Ruff format/check, `manage.py check`, le contrôle des migrations,
  `npm run lint:web` et `git diff --check` sont verts. L’image Compose `web` a
  été reconstruite. Le JavaScript WebAuthn a été relu manuellement : Node 20 et
  ESLint ne sont pas encore disponibles dans l’environnement local.

## Blocages

- Les corrections fonctionnelles 1 à 8 sont closes sur données synthétiques.
- Le raccordement moteur réel reste interdit tant que les contrats de la
  correction 9 et les portes de sécurité institutionnelles ne sont pas
  explicitement validés.
- Les données réelles restent interdites jusqu’à la clôture de la porte de
  sécurité institutionnelle.

## Prochaine action

Reprendre depuis la charte graphique validée, puis proposer l’adaptation des
pages d’étude avec des onglets horizontaux et des états explicites. Ne pas
engager la refonte responsive avant présentation des propositions. Le
raccordement scientifique réel et le lot 7 restent hors périmètre.
