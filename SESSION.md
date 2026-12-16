# Continuité de session — AlleleFounder Web

**Mise à jour :** 16 décembre 2026

## Reprise immédiate

- Lire intégralement `AGENTS.md` et ce fichier avant toute action. Pour toute
  modification ou revue HTML/CSS/JavaScript, appliquer intégralement le skill
  `web-code-conventions` avant de travailler.
- Le travail sur `feature/login-interface-refresh` consolide l'assistant IA de
  la synthèse bibliographique après le commit
  `a95eefe feat: enrichir le contexte clinique des études`. Les lots
  ergonomiques 1 à 5, l'aide associée et l'accès lecteur au mode « Expliquer »
  sont inclus. Ne pas créer d'autre commit ni pousser sans demande explicite.
- Le **lot 1 de l’assistant de révision** a été testé et corrigé dans l’aperçu
  clinique non publié. Il permet de sélectionner un passage simple ou
  multiligne, demander une correction de forme, attendre la proposition
  asynchrone, comparer avant/après, puis appliquer ou écarter explicitement la
  proposition. La position de la zone de travail est conservée pendant les
  rechargements et lors des actions finales.
- L’interface de révision est désormais contextuelle : une sélection valide
  fait apparaître « Demander à l’IA » près de la fin du passage, et le clic droit
  ouvre le même assistant comme raccourci. Le bouton reste contenu dans la zone
  visible et se place au-dessus de la sélection lorsque l’espace manque dessous.
  L’assistant s’affiche désormais dans un panneau latéral non modal : il partage
  l’espace avec le document sur ordinateur et se superpose depuis la droite sur
  petit écran, sans fond bloquant. Sa hauteur s’arrête avant le footer applicatif.
  Il regroupe le passage, quatre consignes rapides en grille de deux colonnes,
  un prompt compact, puis les boutons « Expliquer » et « Réviser » avant
  l’attente asynchrone. La surface grise du formulaire remplit la hauteur
  disponible sans agrandir les champs ; l’action principale reste regroupée
  avec les modes et les demandes rapides utilisent des libellés courts pour
  conserver deux rangées compactes. Il distingue une explication
  pédagogique en lecture seule d’une proposition de révision. Seule la révision
  présente la comparaison et les actions humaines « Appliquer » ou « Écarter ».
- Le mode « Expliquer » accepte un terme ou un passage scientifique ou médical,
  répond en langage accessible et sépare la définition générale des conclusions
  impossibles sans contexte. Il ne propose aucune application au texte, aucun
  diagnostic et aucun conseil médical. Le cas synthétique « épissage » a été
  traité avec succès par `assistant-worker` sans modifier la synthèse.
- Le mode « Expliquer » est accessible aux membres lecteurs avec leur connexion
  OpenAI personnelle. Leur panneau masque tous les préréglages et contrôles de
  révision ; le serveur refuse une demande de révision forgée et ne leur expose
  que leurs propres demandes d'explication. Les actions « Réviser », « Appliquer »
  et « Écarter » restent réservées aux rôles d'écriture.
- Le parcours manuel complet « Écarter » puis « Appliquer » est validé sur
  données synthétiques. Le texte hors sélection, les citations numériques et
  la bibliographie restent inchangés ; l’application exige une action humaine
  et remet la synthèse au statut brouillon.
- L’assistant ne constitue pas un tchat général et ne peut pas modifier la
  sélection des publications. Son fil compact reste lié au passage choisi ; une
  question complémentaire peut reprendre ce passage et une nouvelle sélection
  est explicite. La validation humaine reste obligatoire avant toute révision.
- Les lots ergonomiques 3 à 5 mettent à jour localement le fil lors de la demande,
  du suivi asynchrone, de l’application ou du rejet. Les routes conservent leurs
  redirections sans JavaScript. L’en-tête du panneau reste fixe, seul son contenu
  défile, et sa hauteur est bornée à la partie réellement visible de la fenêtre.
  Les réponses ne répètent plus la demande de l’utilisateur et la fermeture du
  panneau utilise une croix compacte avec un libellé accessible. Les erreurs de
  transport restent affichées dans le panneau avec une reprise possible.
- Pendant une demande asynchrone, le formulaire reste affiché et ses contrôles
  sont temporairement désactivés. Le bouton principal porte le spinner et le
  libellé d’attente ; aucun fragment intermédiaire ne remplace le formulaire.
  La réponse prête est ajoutée sous le passage sélectionné et avant le prompt,
  sans changer la position du document. Les explications se limitent au texte
  utile et s’empilent pour le passage courant. Une nouvelle sélection vide ce fil.
  Une révision conserve uniquement sa proposition et les décisions humaines
  explicites « Appliquer » et « Écarter ».
- L’environnement local est prêt sur `http://127.0.0.1:8000`. La migration
  `studies.0020` est appliquée ; les services Compose `web` et
  `assistant-worker` sont reconstruits et actifs. La readiness répond sur
  `http://127.0.0.1:8000/health/ready/`.
- Dernière validation complète : 236 tests Django réussis sur PostgreSQL avec
  les réglages de test. Ruff, les 20 tests JavaScript, `npm run lint:web`, le
  contrôle Django, `makemigrations --check --dry-run` et `git diff --check` sont
  verts. L’image web a été reconstruite et la readiness locale répond
  correctement. Un contrôle Chrome a borné le panneau dans les viewports
  1 440 × 900 et 390 × 844, sans changement d’URL ni de position lors de son
  ouverture et de sa fermeture.
- Validation ciblée du fil sous le passage : 3 tests Django réussis sur
  PostgreSQL, 17 tests JavaScript et `npm run lint:web` réussis. L’image web a
  été reconstruite et la readiness locale répond correctement.
- Validation de l'accès lecteur à l'explication : les 51 tests des vues d'étude
  réussissent sur PostgreSQL, dont le refus de la révision et l'isolation des
  réponses entre utilisateurs.
- Le message de reprise « Le suivi automatique est interrompu » ne s’affiche
  plus en permanence : sa règle de présentation respecte explicitement
  l’attribut `hidden`. Le worker et le suivi HTTP avaient bien terminé la tâche ;
  le défaut était uniquement visuel. Un test CSS ciblé protège cet état.
- La surface grise du fil adopte désormais la hauteur réelle de ses réponses
  tout en conservant la hauteur minimale du panneau. Plusieurs explications ne
  débordent donc plus au travers de sa bordure. Un test CSS ciblé protège ce
  comportement.
- Les décisions « Écarter » et « Appliquer la correction » utilisent le format
  compact de l’assistant. Une confirmation d’application précédente est retirée
  dès qu’une nouvelle demande démarre, afin de ne pas la confondre avec une
  proposition plus récente encore à valider.
- Le texte des réponses de l’assistant utilise la taille compacte
  `--text-sm` (0,9 rem), distincte de la typographie plus grande du panneau et
  légèrement supérieure à celle du passage sélectionné pour préserver la
  lisibilité du fil.
- Lorsque le panneau est ouvert, une nouvelle sélection terminée dans la
  synthèse remplace directement le passage du fil sans repasser par « Demander
  à l’IA ». Le prompt et le mode restent disponibles, tandis que les réponses
  de l’ancien passage sont retirées. Le remplacement est bloqué pendant une
  génération et tant qu’une révision attend « Appliquer » ou « Écarter ».
- Le déclencheur contextuel « Demander à l’IA » utilise désormais le format
  compact de l’assistant (`--target-compact`, `--text-xs` et espacement réduit)
  afin de ne plus masquer visuellement le passage sélectionné.
- Le déclencheur compact rouvre toujours le panneau lorsqu’un passage est
  sélectionné. Si une génération ou une décision de révision bloque le
  remplacement, il conserve le passage courant et affiche l’état à traiter au
  lieu de donner l’impression que le bouton est inactif.
- Le panneau reste désormais fermé après tout chargement ou rechargement de la
  page, même si une tâche est active ou qu’une réponse est prête, en échec ou
  obsolète. Le suivi asynchrone continue en arrière-plan ; l’ouverture exige une
  sélection et une action explicites de l’utilisateur.
- Le texte principal de la synthèse clinique est justifié avec césure
  automatique. Cette présentation reste limitée au document ; les réponses de
  l’assistant conservent leur alignement de lecture compact.
- Le Centre d’aide présente désormais « Visualiser et réviser la synthèse
  bibliographique » comme sous-chapitre de « Contexte clinique et
  bibliographie ». Le guide décrit l’aperçu, les citations, le tableau
  comparatif, l’annexe et le parcours final de l’assistant avec deux captures
  exclusivement synthétiques.
- Contraintes inchangées : données synthétiques uniquement, aucun lancement du
  moteur réel, aucune modification de `../Effet_fondateur2`, aucun début de
  raccordement scientifique du lot 7.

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
- Les pages principales d’une étude partagent désormais un parcours horizontal
  de huit actions, de Contexte à Gel. L’action courante reste indépendante des
  états renseigné, validé, en cours et non renseigné ; chaque état associe un
  libellé et un pictogramme à sa couleur. Les écrans secondaires conservent un
  retour contextuel sans répéter le parcours complet. Le défilement horizontal
  reste local au composant et n’engage pas la refonte responsive globale. La
  barre continue utilise des segments jointifs et des libellés non cassés ; la
  numérotation native parasite et les cartes imbriquées ont été supprimées.
  Les segments adoptent une silhouette de languette oblique sobre, sans effet
  brillant et sans numérotation visible, tout en conservant les statuts
  accessibles et la palette validée. Les huit pages principales utilisent un
  titre compact « Préparation étape N » ; la barre ne répète plus de titre au-
  dessus des onglets. L’introduction redondante de l’étape Contexte a été
  retirée. Le premier bloc de saisie est désormais joint aux onglets, aligné
  sur leur pleine largeur et dépourvu d’arrondis dans ses angles supérieurs.
  La largeur minimale et l’espacement des onglets ont été réduits pour garder
  la barre compacte dans la zone de travail sur ordinateur.
- La synthèse d’une étude ne présente plus la table de traçabilité du brouillon.
  Les événements de révision restent conservés en base et utilisés par les
  contrôles métier ; seule leur lecture inutile sur cette page a été retirée.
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

- Conserver la matrice prudente des besoins d’analyse dans l’interface tant
  qu’un profil autonome, public, versionné et qualifié n’a pas été publié par
  `Effet_fondateur2`. Les modes autonomes ROH, phasage et LD ainsi que
  l’analyse ADMIXTURE + Shannon restent proposés ou ouverts, et non acquis.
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
- Conserver un parcours commun aux huit actions principales d’une étude et
  dériver leurs états des données persistées, sans les confondre avec la page
  actuellement affichée.

## Documentation mise à jour

- `MAJ_effetfondateur2.md` : feuille de route des futurs contrats moteur,
  écarts observés par analyse et adaptations à appliquer ensuite dans
  l’interface, sans modification du dépôt moteur.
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
  palette, typographie, parcours d’étude, accessibilité et règles d’évolution.
- `docs/conventions-profile.md` : découpage CSS complété pour les feuilles de
  composants et de pages chargées après les fondations communes.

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
- Après harmonisation transversale des pages d’étude, les 36 tests ciblés de
  sélecteurs, vues d’étude, sources et snapshots ainsi que la suite complète de
  189 tests réussissent sur PostgreSQL. Ruff format/check, `manage.py check`,
  `makemigrations --check --dry-run`, `npm run lint:web` et
  `git diff --check` sont verts. Aucun JavaScript applicatif ni dépendance
  front-end n’a été ajouté. L’image Compose `web` a été reconstruite depuis
  l’arbre de travail et la readiness répond sur `http://127.0.0.1:8000`.
- Après revue visuelle de la barre d’actions, les deux tests de rendu ciblés et
  `npm run lint:web` réussissent. L’aperçu Compose sert la barre continue sans
  marqueurs de liste ni rupture des libellés ; la readiness reste verte.
- L’étape Contexte reprend la maquette validée : modèle de transmission, effet
  du variant, pénétrance, huit cartes d’analyses et document de préparation du
  run. Le brouillon est versionné et audité ; sa prévisualisation ne persiste
  pas les choix et aucun calcul ni run n’est publié. L’identité administrative
  n’est plus répétée dans cette étape.
- La sélection ADMIXTURE + Shannon est explicitement marquée non implémentée
  dans le moteur. Les catégories de fichiers sont dérivées sans chemin
  physique ni donnée génétique. La migration `studies.0006` est appliquée
  dans l’environnement Compose.
- Le catalogue de préparation distingue désormais, pour chaque analyse, les
  sections de données requises, facultatives et non requises ainsi que les
  fichiers ou références obligatoires et facultatifs. La fusion de plusieurs
  analyses applique la priorité requis puis facultatif. Après confrontation au
  moteur, KING et la PCA interne sont les seuls usages indépendants qualifiés.
  ROH, phasage ciblé, LD local, IBS/IBD explicite et effet fondateur restent
  liés au pipeline centré sur la cible et exigent donc les cinq sections dans
  la préparation actuelle. Le pedigree de phasage reste un fichier facultatif.
  Les modes autonomes correspondants restent à développer ; ADMIXTURE avec
  Shannon n’a aucun contrat actif. Le document de préparation restitue cette
  matrice. L’interface applique aussi cette fusion en direct et après
  enregistrement : les onglets non requis restent visibles mais non activables,
  les onglets facultatifs restent accessibles et l’absence de sélection ne
  bloque rien. ADMIXTURE avec Shannon est désactivé tant que son contrat moteur
  n’existe pas.
- Les 44 tests ciblés du catalogue et des vues d’étude réussissent après cet
  alignement. Ruff, Django check, le contrôle des migrations,
  `npm run lint:web` et `git diff --check` sont verts. L’image Compose `web` a
  été reconstruite sans exécuter le moteur scientifique.
- La logique de sélection est appliquée dans le parcours : la fusion est testée
  en JavaScript, l’état enregistré est recalculé côté serveur et les liens non
  requis sont retirés de la navigation clavier et pointeur. Les 49 tests ciblés
  du catalogue, des sélecteurs et des vues réussissent, ainsi que le test de
  rendu ajouté ensuite. L’aperçu Compose sert les trois nouveaux modules
  JavaScript et reste prêt sans lancement du moteur.
- Les 34 tests ciblés des services et vues d’étude réussissent sur PostgreSQL.
  Ruff ciblé, `manage.py check`, `makemigrations --check --dry-run` et
  `npm run lint:web` sont verts. Le rendu de Contexte a été relu dans Chrome en
  format ordinateur.
- La suite complète compte désormais 194 tests réussis sur PostgreSQL. Le test
  de rendu des sources suit le libellé actuel sans réintroduire la traçabilité
  retirée, et le test de migration historique utilise le registre correspondant
  au schéma réellement appliqué.
- L’étape Contexte commence désormais par un bloc clinique distinct du modèle
  de transmission. Il conserve syndrome, gène, termes phénotypiques,
  description destinée au rapport, validation humaine et références
  bibliographiques tenantées.
- Une référence de rapport conserve PMID, PMCID, DOI, archive ouverte, dates de
  contrôle, statut d’identité, accès et statut éditorial. Une source ne peut
  être sélectionnée que si elle est vérifiée, ouverte et non rétractée.
- La liste bibliographique affiche cinq lignes avant un défilement interne,
  propose des filtres et ouvre le texte intégral dans une archive autorisée.
  L’aperçu du rapport place les seules références sélectionnées et vérifiées
  dans l’annexe Bibliographie.
- Une référence relue et jugée non pertinente peut désormais être écartée. Elle
  est désélectionnée et exclue du rapport comme de la génération OpenAI, mais
  reste auditée et restaurable depuis le filtre « Écartées ». Une nouvelle
  recherche ne la réactive pas automatiquement. La migration `studies.0010`
  ajoute cet état sans supprimer les références historiques.
- Une recherche bibliographique réussie remplace désormais le corpus visible
  précédent. Un changement de syndrome ou de gène archive immédiatement les
  références et sélections actives ; elles restent conservées pour l’audit mais
  sont exclues de la page, du rapport et des générations suivantes. La migration
  additive `studies.0016` marque le corpus courant sans supprimer l’historique.
- Le modèle de transmission reste une observation clinique indépendante de la
  littérature, notamment pour les cohortes locales à effet fondateur. Aucun
  rapprochement ou avertissement automatique n’est produit.
- La page Contexte propose désormais un contrôle compact ouvrant un popover
  natif pour la connexion OpenAI personnelle. La clé est testée côté serveur,
  chiffrée au repos avec une clé d’application dédiée, jamais réaffichée et
  supprimable par son propriétaire. Le statut, les quatre derniers caractères
  et l’identifiant facultatif du projet sont les seules informations visibles.
- Le test utilise une URL OpenAI HTTPS fixe avec un délai borné. Il n’envoie ni
  contenu clinique, ni bibliographie, ni donnée d’étude. Les échecs sont
  audités sans secret et une nouvelle clé refusée n’est pas conservée.
- Les boutons de recherche et de génération enregistrent désormais le contexte
  puis planifient une tâche PostgreSQL durable ; aucun appel externe n’est
  exécuté dans la requête HTTP. Un worker documentaire distinct du worker
  scientifique traite les tâches avec bail et reprise après expiration.
- Europe PMC et PubMed sont interrogés en parallèle depuis le worker. La
  recherche accepte un syndrome ou une maladie sans gène connu, un gène sans
  syndrome rattaché, ou les deux ; seul le cas où les deux champs sont vides est
  refusé. Chaque catalogue reçoit uniquement les critères disponibles et le
  filtre local contrôle le syndrome ou le symbole du gène sans inventer leur
  association. Les termes génériques et le numéro de sous-type ne réduisent plus
  artificiellement le corpus. Seules les notices avec résumé, PMID, PMCID et
  lien d’archive ouvert sont conservées, puis dédupliquées sans perdre leur
  provenance. La génération OpenAI transmet le syndrome, le gène et les titres,
  résumés publics et PMCID sélectionnés, avec `store: false` et un schéma JSON
  strict.
- Une citation absente du corpus vérifié invalide toute la réponse. Le texte
  généré revient toujours au statut de brouillon et exige une validation
  humaine ; aucune donnée individuelle, génétique, familiale ou de fichier ne
  fait partie du contrat.
- La migration `studies.0007` ajoute le contexte clinique et les références
  bibliographiques sans modifier les objets historiques.
- La migration `studies.0008` ajoute les résumés bibliographiques publics et la
  file `ClinicalResearchTask` sans modifier les objets historiques. Elle est
  appliquée dans l’environnement Compose.
- La migration `studies.0009` conserve pour chaque référence la ou les sources
  de découverte Europe PMC et PubMed, en recopiant le fournisseur des
  références existantes sans modifier leur contenu.
- Les 49 tests ciblés des modèles, services et vues d’étude réussissent sur
  PostgreSQL. Ruff, Django check, le contrôle des migrations et
  `npm run lint:web` sont verts pour ce sous-lot.
- La suite complète compte désormais 200 tests réussis sur PostgreSQL. Le bloc
  clinique a été relu dans l’aperçu Compose en format ordinateur : il précède
  le modèle de transmission, reste aligné sur la ligne d’onglets et limite la
  bibliographie à cinq lignes avant défilement interne. Les données synthétiques
  temporaires utilisées pour cette vérification ont été supprimées.
- Les états de survol et d’activation des boutons de l’étape Contexte fixent
  désormais explicitement la couleur du texte. Chrome mesure des contrastes
  compris entre 8,43:1 et 10,28:1 pour les boutons, filtres bibliographiques et
  onglets ; un test de non-régression porte la suite complète à 201 tests.
- L’aperçu Compose servait encore l’ancienne feuille CSS après cette correction.
  L’image `web` a été reconstruite et le service recréé ; la feuille `base.css`
  servie est désormais identique à la source corrigée et la readiness
  PostgreSQL reste verte.
- La migration `accounts.0005` ajoute la connexion OpenAI personnelle sans
  modifier les objets d’étude historiques. Les 5 tests ciblés du chiffrement,
  de l’interface, du refus, de la suppression et des en-têtes HTTP réussissent
  sur PostgreSQL, puis la suite complète de 201 tests réussit. Le développement
  local utilise désormais le stockage statique non manifesté attendu par
  Django ; le stockage haché de production reste inchangé. Ruff, Django check,
  le contrôle des migrations et `npm run lint:web` sont verts. L’image Compose
  `web` a été reconstruite, `accounts.0005` a été appliquée et la readiness
  répond sur `http://127.0.0.1:8000`.
- Les 9 tests ciblés des adaptateurs, de la file documentaire, du worker et du
  POST sans réseau réussissent sur PostgreSQL. La suite complète compte 201
  tests réussis ; Ruff format/check, Django check, le contrôle des migrations,
  `npm run lint:web` et `git diff --check` sont verts. Les images `web` et
  `assistant-worker` ont été reconstruites et le worker documentaire est actif.
- Le filtrage local tolère la variation « Adams Olivier » et ne demande plus que
  « type 2 » figure littéralement dans chaque résumé. La fenêtre de recherche
  passe à 100 notices par catalogue. L’essai public Adams-Oliver type 2/DOCK6
  du 14 décembre 2026 retient 49 références Europe PMC et 46 PubMed, soit 63
  références ouvertes distinctes après dédoublonnage par PMCID.
- Les 12 tests ciblés des adaptateurs et de l’orchestration bibliographique, le
  test aller-retour de `studies.0009` et les tests de service/rendu concernés
  réussissent. La suite complète compte 231 tests réussis sur PostgreSQL avec
  `DJANGO_DEBUG=true` et les écritures de prévisualisation développeur
  désactivées, valeurs attendues par la suite de test.
- Le premier essai réel de génération a confirmé que la clé personnelle et le
  modèle `gpt-6-luna` sont accessibles, mais que le compte API utilisé renvoie
  `credit_balance_exhausted`. L’adaptateur distingue désormais les crédits
  épuisés, la limitation temporaire, le refus d’accès, le modèle inaccessible
  et la requête invalide sans exposer le corps distant ni un secret.
- Les 13 tests ciblés de la recherche clinique et la suite complète de 201
  tests réussissent sur PostgreSQL après cette correction. Ruff ciblé, Django
  check, le contrôle des migrations et `git diff --check` sont verts. L’image
  `assistant-worker` a été reconstruite et le diagnostic sûr est actif.
- La page Contexte suit automatiquement les tâches documentaires actives par
  un endpoint JSON tenanté sans cache. Elle désactive les actions concernées
  pendant le traitement puis se recharge une seule fois à sa fin, afin
  d’afficher le résultat ou le diagnostic sans intervention manuelle. La
  position verticale est désormais conservée lors de la soumission et du
  rechargement final : une recherche bibliographique ou une génération de
  synthèse ne renvoie plus l’utilisateur en haut de la page.
- Les 27 tests de vues d’étude et la suite complète de 203 tests réussissent
  sur PostgreSQL. `npm run lint:web`, Ruff ciblé, la syntaxe JavaScript, Django
  check, le contrôle des migrations et `git diff --check` sont verts. L’image
  `web` a été reconstruite ; la readiness et le nouveau module statique sont
  servis dans l’aperçu Compose.
- Node 22.24.0 LTS est installé avec NVM et épinglé dans `.nvmrc`. ESLint est
  intégré à `npm run lint:web` avec ses dépendances de développement épinglées ;
  le JavaScript applicatif est désormais contrôlé automatiquement. La chaîne
  web complète, les 27 tests de vues d’étude, Django check, le contrôle des
  migrations, `npm audit` sans vulnérabilité et `git diff --check` réussissent.
- La configuration Prettier porte désormais un nom reconnu par Prettier 3 ; les
  sources CSS et JavaScript ont été normalisées avec les règles réellement
  déclarées par le dépôt. Le suivi documentaire borne chaque requête à dix
  secondes, valide la réponse, évite les requêtes concurrentes et libère timer
  et connexion au départ de la page. Les 27 tests de vues d’étude, la syntaxe
  Node, la chaîne web, Django check, le contrôle des migrations, `npm audit`
  sans vulnérabilité et `git diff --check` réussissent après cette correction.
- Les références bibliographiques peuvent être écartées puis restaurées sans
  suppression de leur historique ; l’exclusion résiste aux recherches
  suivantes. Le corpus public Adams-Oliver type 2/DOCK6 mesuré atteint 63
  références distinctes ouvertes. Les 59 tests ciblés et la suite complète de
  206 tests réussissent sur PostgreSQL. Ruff format/check, Django check,
  `makemigrations --check --dry-run`, `npm run lint:web` sous Node 22.24.0 et
  `git diff --check` sont verts. La migration `studies.0010` est appliquée dans
  l’aperçu local ; `web` et `assistant-worker` ont été reconstruits et la
  readiness PostgreSQL répond correctement.
- Le contrôle final du contexte clinique est réduit à un pied de formulaire :
  un message dynamique indique le prochain état utile, puis « Prévisualiser le
  rapport », « Valider la description » et « Enregistrer » sont regroupés sur
  une même ligne. Après validation, l’action devient « Description validée »
  et reprend le vert principal ; elle retrouve son état orange si le contenu
  repasse en brouillon. Les routes, autorisations et conditions métier restent
  inchangées.
- La création d’une étude se fait désormais depuis « Nouvelle étude » dans un
  dialogue administratif centré sur la liste des études. Son titre utilise la
  hiérarchie compacte de la charte ; les validations restent visibles dans la
  fenêtre et une création réussie ouvre l’étape Contexte. Le formulaire
  administratif et son grand titre ont été retirés de la page Contexte.
- Dans le contexte clinique, la connexion IA est placée sous le titre du bloc
  et la recherche de références apparaît sous les critères cliniques, avec son
  état sur la même ligne. Le bouton de réinitialisation ambigu a été retiré. Chaque
  référence utilise une ligne plus compacte : titre réduit, auteurs, PMID et
  PMCID regroupés, lien externe sous forme d’icône et retrait par une croix.
  La provenance Europe PMC/PubMed et l’état redondant « Identité confirmée » ne
  sont plus répétés dans chaque ligne. Le résumé clinique est placé après la
  sélection bibliographique et avant les actions finales ; une information
  unique précise que seuls les articles pertinents cochés alimentent sa
  génération et rappelle leur ajout à l’annexe Bibliographie. L’avertissement
  redondant sous son champ a été retiré.
- Le résumé clinique attendu passe à 1 000–3 000 mots. Cette plage est affichée
  sous le champ, imposée à la génération OpenAI et contrôlée lors de la
  validation humaine ; le champ reste enregistrable comme brouillon pendant sa
  rédaction.
- Le champ de rédaction est désormais nommé « Synthèse clinique et scientifique
  destinée au rapport », afin de refléter son origine documentaire et sa portée.
- Les tests ciblés de recherche, retrait et suivi documentaire ainsi que la
  suite complète de 208 tests réussissent sur PostgreSQL après ces ajustements.
  Ruff ciblé, Django check,
  `makemigrations --check --dry-run`, `npm run lint:web` sous Node 22.24.0 et
  `git diff --check` sont verts. L’image Compose `web` a été reconstruite et la
  readiness PostgreSQL répond sur `http://127.0.0.1:8000/health/ready/`.
- La génération clinique suit désormais un travail préparatoire explicite. Le
  worker récupère le texte intégral public par l’API BioC officielle de PMC,
  conserve son empreinte et son niveau de lecture, puis produit une fiche de
  preuve homogène par article avant la rédaction. La synthèse finale est
  thématique, refuse un corpus limité aux seuls résumés, contrôle les PMCID
  visibles et conserve son plan ainsi qu’une matrice comparative lorsque deux
  publications pertinentes ou plus sont disponibles. La préparation se déroule
  en arrière-plan et n’encombre plus la page Contexte, qui conserve seulement
  l’état de la tâche. La page Synthèse et l’aperçu du rapport rendent le plan et
  la matrice sous forme de tableau accessible. L’aperçu non publié avertit que
  la synthèse se limite au corpus en accès libre analysé et qu’une recherche
  bibliographique complémentaire peut être nécessaire. Il rappelle également
  que l’assistance IA facilite une première synthèse sans remplacer la lecture
  intégrale et l’évaluation critique des articles sélectionnés. Les marqueurs
  PMCID produits pour le contrôle interne sont convertis en citations Vancouver
  numériques selon leur première apparition ; l’ordre correspondant est
  conservé pour l’annexe bibliographique. La migration de données
  `studies.0015` normalise également les marqueurs historiques des synthèses
  encore au statut brouillon, sans appel OpenAI et sans réécrire les textes
  déjà validés humainement.
  La migration `studies.0017` rend le syndrome et le gène individuellement
  facultatifs ; `studies.0018` impose en base au moins un critère de recherche.
  Les adaptateurs
  Europe PMC et PubMed construisent leur requête uniquement avec les critères
  disponibles ; les instructions de synthèse conservent explicitement un critère
  absent au lieu d’inventer une association. Les 103 tests de l’application
  `studies` réussissent sur PostgreSQL. La suite globale exécute 265 tests : 256
  réussissent et 9 assertions hors de ce lot restent incompatibles avec les noms
  de fichiers statiques hachés ou la réauthentification de l’environnement Compose.
  Ruff, Django check, le contrôle des migrations, `npm run lint:web` et
  `git diff --check` sont verts. Trois tests JavaScript contrôlent également la
  clé de page et le rejet des positions de défilement invalides.
- Le guide du Centre d’aide pour l’étape Contexte suit désormais la page réelle :
  critères syndrome ou gène, corpus Europe PMC/PubMed remplacé à chaque recherche,
  sélection et vérification humaine des articles, connexion OpenAI personnelle,
  synthèse assistée et ses limites, modèle de transmission indépendant et document
  de préparation des analyses. L’ancienne capture consacrée à l’identité
  administrative et à l’assemblage a été retirée du guide. Les 15 tests du Centre
  d’aide réussissent sur PostgreSQL avec les noms d’assets hachés de production ;
  Ruff ciblé, `npm run lint:web` et `git diff --check` sont verts. Le guide commence
  par la configuration de l’assistant IA, conformément à l’ordre d’usage, et cinq
  captures réelles ciblées illustrent désormais la connexion, les critères, la
  bibliographie, la synthèse et la préparation des analyses sans exposer de clé.
  Les guides contextuels utilisent toute la largeur de travail disponible afin
  que ces captures et leurs explications restent lisibles sur ordinateur. La
  capture verticale de connexion IA conserve toutefois la largeur réelle du
  dialogue et reste centrée, sans agrandissement à la largeur du guide.
- Les 109 tests de l’application `studies`, dont six nouveaux tests du contrat
  de besoins, réussissent sur PostgreSQL. Ruff ciblé, la compilation Python,
  `npm run lint:web` et `git diff --check` sont verts.
- Lorsque la préparation des analyses est modifiée sur la page Contexte, un
  clic sur un onglet autorisé enregistre désormais le brouillon avant la
  navigation. Les niveaux requis, facultatif et non requis restent ainsi
  actifs sur Familles et les autres étapes. La destination est limitée côté
  serveur aux huit routes du parcours. Les 39 tests de vues d’étude et les six
  tests JavaScript réussissent ; Ruff, les contrôles Django, le contrôle des
  migrations, `npm run lint:web` et `git diff --check` sont verts.
- Le lot 1 de l’assistant de révision est disponible dans l’aperçu clinique non
  publié. L’analyste sélectionne un passage exact de la synthèse, formule une
  consigne courte, puis le worker documentaire prépare une proposition
  structurée. Le texte courant et la proposition sont comparés avant une action
  humaine explicite « Appliquer » ou « Écarter » ; aucune réponse OpenAI ne
  modifie directement le brouillon. Une application remet la synthèse au statut
  brouillon, invalide sa validation antérieure et avance la révision de l’étude.
  Les citations numériques doivent être conservées à l’identique et une
  proposition devenue obsolète est refusée. Ce lot ne modifie pas encore la
  sélection des publications et ne conserve aucune conversation libre.
- La migration additive `studies.0019` conserve les demandes, propositions,
  états et auteurs de révision. La suite complète compte 225 tests réussis sur
  PostgreSQL. Ruff, Django check, `makemigrations --check --dry-run`,
  `npm run lint:web` et `git diff --check` sont verts. Les images Compose `web`
  et `assistant-worker` ont été reconstruites, la migration a été appliquée et
  la readiness locale répond sur `http://127.0.0.1:8000/health/ready/`.
- Le test manuel du lot 1 a confirmé le contrôle humain explicite, l’intégrité
  du texte hors sélection, des citations et de la bibliographie, ainsi que les
  états d’attente, de succès et d’erreur. Deux défauts ont été corrigés : la
  position est maintenant lue et restaurée sur la zone de travail réellement
  défilée, et les retours de ligne CRLF envoyés par le navigateur sont
  normalisés avant le contrôle des bornes d’une sélection multiligne.
  Une nouvelle proposition multiligne synthétique a été traitée puis écartée.
  Chrome a mesuré une position identique de 3 500 px avant et après
  rechargement, avec suppression de l’état temporaire après restauration.
  La suite complète compte 226 tests réussis sur PostgreSQL ; Ruff et la chaîne
  `npm run lint:web`, dont sept tests JavaScript, sont verts. L’image Compose
  `web` a été reconstruite et la readiness locale répond correctement.
- La révision contextuelle a été contrôlée dans Chrome avec des données
  synthétiques. Le clic droit ouvre la fenêtre avec la sélection exacte ; les
  préréglages alimentent le prompt, les états attente, erreur et succès restent
  dans la même fenêtre, et une proposition réussie a été explicitement écartée.
  L’état d’erreur permet de sélectionner un nouveau passage. Le rendu reprend
  la palette, les surfaces, la typographie et les actions de la charte sans CSS
  ni JavaScript inline.

## Blocages

- Les corrections fonctionnelles 1 à 8 sont closes sur données synthétiques.
- Le raccordement moteur réel reste interdit tant que les contrats de la
  correction 9 et les portes de sécurité institutionnelles ne sont pas
  explicitement validés.
- Les données réelles restent interdites jusqu’à la clôture de la porte de
  sécurité institutionnelle.

## Prochaine action

Contrôler manuellement avec un compte lecteur que le panneau ne propose que
« Expliquer », puis tester la sélection continue au pointeur et au clavier,
ainsi que la conservation du prompt et la réinitialisation du fil. Vérifier aussi
le verrouillage pendant une génération et avant les décisions d’application ou
de rejet d’une révision avec un compte analyste. Corriger
ensuite les défauts observés avant d’étendre le périmètre. L’assistant ne doit
jamais modifier seul le texte, les citations ou la bibliographie, ni devenir un
tchat libre. Avant toute préproduction, faire autoriser les flux PMC, Europe
PMC et OpenAI, le modèle, les quotas et l’observabilité par la gouvernance
institutionnelle. Le raccordement scientifique réel, la qualification
d’ADMIXTURE + Shannon et le lot 7 restent hors périmètre.
