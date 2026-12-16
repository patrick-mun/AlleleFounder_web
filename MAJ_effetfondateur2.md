# Suivi des mises à jour d’Effet_fondateur2

## Objet du document

Ce document prépare les évolutions à réaliser ultérieurement dans le moteur
`../Effet_fondateur2`, puis les adaptations correspondantes dans AlleleFounder
Web. Il sert de feuille de route entre les deux dépôts pendant que l’interface
est construite et stabilisée.

Il ne constitue ni une autorisation de modifier le moteur, ni une qualification
scientifique des fonctions proposées. Toute évolution du moteur devra être
réalisée dans son propre dépôt, relue selon ses conventions, testée sur des
données synthétiques et publiée sous la forme d’un contrat versionné.

État de référence : audit du moteur et de l’interface effectué le 15 décembre
2026.

## Légende de suivi

- **Décidé** : règle d’intégration déjà retenue et à préserver.
- **Proposé** : évolution envisagée, à confirmer dans le dépôt moteur.
- **Ouvert** : choix scientifique ou technique qui nécessite encore une
  décision explicite.
- **Interdit** : comportement contraire aux frontières du projet.

## Frontières à préserver

- **Décidé** — Toutes les méthodes, formules, transformations de génotypes et
  interprétations scientifiques restent dans `Effet_fondateur2`.
- **Décidé** — Django prépare des contrats, contrôle les autorisations et
  présente les résultats ; il ne lance jamais PLINK, KING, bcftools, SHAPEIT5,
  Java ou un moteur IBD dans une requête HTTP.
- **Décidé** — Toute exécution scientifique passe par un worker isolé et cible
  un plan résolu immuable.
- **Décidé** — Chaque run conserve la version publiée du moteur, sa révision
  Git, le digest de l’image scientifique et les versions de ses contrats.
- **Décidé** — Une absence de résultat reste `NON ÉVALUÉ` ou `INDISPONIBLE` ;
  elle ne devient jamais un résultat négatif.
- **Décidé** — Les snapshots et runs historiques restent lisibles. Une nouvelle
  décision ou un nouveau contrat produit une nouvelle version, sans réécriture
  d’un objet immuable.
- **Interdit** — Importer dans le web une fonction privée du moteur ou recopier
  une règle scientifique pour contourner l’absence d’API publique.
- **Interdit** — Lancer le moteur réel, utiliser des données réelles ou ouvrir
  le raccordement scientifique du lot 7 avant validation des portes prévues.
- **Interdit** — Modifier `../Effet_fondateur2` depuis une tâche du dépôt web
  sans demande explicite.

## État observé au 15 décembre 2026

| Analyse proposée dans l’interface | État observé dans le moteur | État actuel de l’interface | Écart à traiter |
| --- | --- | --- | --- |
| Parenté — KING | Étape exploitable sans cible ; registre, contrôle qualité et panel de parenté requis | Sources requises, familles facultatives | Publier un profil autonome et son contrat d’entrées/sorties |
| Structure — PCA interne | PCA interne fondée sur le jeu indépendant KING ; ni cible ni panel externe requis | Sources requises | Publier un profil autonome et préciser les limites d’interprétation |
| Consanguinité — ROH | Étape actuelle intégrée au pipeline centré sur une cible et des cohortes gelées | Cinq rubriques requises ; mention « pipeline fondateur » | Ajouter, si validé, un mode ROH autonome distinct |
| Phasage | Phasage ciblé disponible, mais sa chaîne opérationnelle dépend actuellement du pipeline fondateur | Cinq rubriques requises ; carte génétique et panel de référence attendus | Publier un profil autonome fermé et le découpler des cohortes gelées |
| Déséquilibre de liaison local | Étape actuelle centrée sur la région cible et les cohortes gelées | Cinq rubriques requises | Définir un mode régional autonome ou maintenir explicitement le mode comparatif |
| IBS / IBD | IBS fondateur et IBD explicite sont deux traitements distincts et centrés sur la cible | Une sélection historique les regroupe | Séparer les contrats, les sélections et les résultats |
| ADMIXTURE + Shannon | Aucun contrat actif et qualifié observé | Analyse désactivée | Concevoir, qualifier et publier l’analyse avant activation |
| Effet fondateur | Pipeline composite centré sur la cible, les familles, les groupes, les sources et les génotypes | Cinq rubriques requises | Publier clairement ses dépendances et ses limites sans le réduire à un score unique |

Les besoins affichés par l’interface restent conservateurs tant qu’un profil
autonome n’a pas été publié et qualifié par le moteur.

## Lot M0 — Publier un catalogue de capacités moteur

### Modifications à réaliser dans Effet_fondateur2

- **Proposé** — Publier un manifeste de capacités versionné et lisible sans
  importer le code privé du moteur.
- **Proposé** — Décrire, pour chaque profil d’analyse :
  - son identifiant stable et sa version ;
  - son état (`qualifié`, `expérimental`, `indisponible`) ;
  - ses entrées requises et facultatives ;
  - ses références et outils externes requis ;
  - son graphe fermé d’étapes et ses prérequis ;
  - ses artefacts de sortie et leurs schémas ;
  - ses décisions humaines obligatoires ;
  - ses assemblages et versions d’outils compatibles ;
  - ses limites d’interprétation.
- **Proposé** — Associer au manifeste la version du moteur, la révision Git, le
  digest de l’image et les empreintes des schémas.
- **Décidé** — Définir des états techniques explicites, notamment `SUCCEEDED`,
  `FAILED`, `BLOCKED`, `NOT_EVALUATED` et `UNAVAILABLE`, sans leur attribuer une
  signification scientifique implicite.

### Modifications de l’interface après publication

- Enregistrer chaque release qualifiée et les versions de profils compatibles.
- Remplacer progressivement la matrice codée en dur par un catalogue importé,
  validé et mis en cache côté serveur.
- Refuser un profil inconnu, non qualifié ou incompatible avec les références
  approuvées de l’établissement.
- Afficher les besoins et les limitations provenant du contrat publié, sans
  recalculer une règle scientifique dans le navigateur.
- Conserver une copie empreintée du manifeste utilisé dans le plan résolu.

### Critères de clôture

- Un schéma public, documenté et versionné existe.
- Un manifeste invalide ou inconnu est refusé par le web.
- Le même manifeste produit la même liste d’entrées et d’artefacts attendus.
- Les profils historiques restent interprétables avec leur ancienne version.

## Lot M1 — Parenté avec KING

### Modifications à réaliser dans Effet_fondateur2

- **Proposé** — Publier un profil autonome `kinship_king` qui ne dépend pas
  d’une cible, d’un groupe analytique ni d’un statut clinique.
- **Ouvert** — Formaliser la représentation technique neutre de `FID` lorsque
  l’analyse ne comporte pas de familles médicalement renseignées.
- Décrire les contrôles qualité, le jeu de variants, les seuils configurables,
  les artefacts KING et les avertissements attendus.
- Préciser que la parenté estimée ne constitue ni une preuve d’IBD local, ni une
  conclusion sur l’effet fondateur.

### Modifications de l’interface après publication

- Conserver `Sources` comme rubrique requise et `Familles` comme rubrique
  facultative.
- Maintenir `Cible`, `Groupes` et `Génotypes` visibles mais non requis pour ce
  profil autonome.
- Ajouter au plan résolu l’identifiant du profil, ses paramètres validés et ses
  artefacts attendus.
- Présenter les résultats comme estimations de parenté, avec les limites du
  profil publié.

## Lot M2 — Structure par PCA interne

### Modifications à réaliser dans Effet_fondateur2

- **Proposé** — Publier un profil autonome `internal_pca` fondé sur le jeu
  indépendant qualifié par KING.
- Décrire les contrôles qualité, l’élagage LD, les composantes produites et les
  critères d’exclusion.
- Préciser qu’une PCA interne n’utilise pas automatiquement un panel de
  référence et ne démontre ni origine géographique ni appartenance ethnique.

### Modifications de l’interface après publication

- Renommer si nécessaire la carte en « PCA interne » afin d’éviter la confusion
  avec une analyse d’ascendance supervisée.
- Conserver `Sources` comme seule rubrique requise, sauf évolution explicite du
  contrat moteur.
- Afficher la provenance du jeu indépendant et les exclusions sans exposer de
  données sensibles dans les journaux.

## Lot M3 — Consanguinité par ROH autonome

### Modifications à réaliser dans Effet_fondateur2

- **Proposé** — Ajouter un profil ROH génome entier autonome, distinct du ROH
  actuel intégré au pipeline fondateur.
- **Ouvert** — Décider si le premier profil rend uniquement des mesures par
  individu ou autorise aussi des comparaisons entre cohortes.
- **Ouvert** — Qualifier les assemblages, cartes, paramètres PLINK, tailles
  minimales de segments et critères de qualité applicables.
- Publier séparément les artefacts individuels, les agrégats éventuels et les
  limitations. Aucun seuil ne doit être reproduit dans Django.

### Modifications de l’interface après publication

- Séparer « ROH individuel » du « ROH centré sur la cible » si les deux profils
  restent disponibles.
- Appliquer uniquement les besoins publiés par le profil autonome. Ne pas
  rendre `Cible`, `Familles`, `Groupes` ou `Génotypes` facultatifs avant cette
  publication.
- Permettre le choix du profil et expliquer la différence entre résultat
  individuel et comparaison de cohortes.

## Lot M4 — Phasage autonome

### Modifications à réaliser dans Effet_fondateur2

- **Proposé** — Publier un profil de phasage ciblé dont le graphe ne dépend pas
  de `freeze_cohorts` ni des étapes finales du pipeline fondateur.
- Formaliser comme entrées la région ou cible, les sources, les génotypes de la
  cible, la carte génétique et le panel de référence ; garder le pedigree
  facultatif si le profil qualifié le permet.
- **Ouvert** — Décider si un second profil de phasage autosomal ou génome entier
  est nécessaire.
- Publier les formats phased VCF/BCF, les contrôles de compatibilité, les
  avertissements et les artefacts de traçabilité.

### Modifications de l’interface après publication

- Proposer un choix explicite entre phasage ciblé et phasage étendu si deux
  profils sont publiés.
- Pour le profil ciblé, rendre les rubriques conformes au manifeste ; la cible,
  les sources et les génotypes ne pourront être assouplis que si le contrat le
  permet.
- Rendre le pedigree facultatif sans masquer sa contribution éventuelle à la
  qualité du phasage.
- Contrôler côté serveur la compatibilité assemblage–carte–panel avant de
  compiler le plan.

## Lot M5 — Déséquilibre de liaison local

### Modifications à réaliser dans Effet_fondateur2

- **Ouvert** — Choisir entre deux profils distincts : LD d’une région arbitraire
  et comparaison LD de cohortes centrée sur une cible.
- **Proposé** — Découpler le profil régional autonome des cohortes gelées, si sa
  validité scientifique est confirmée.
- Décrire la région, les variants retenus, la carte, les groupes éventuellement
  requis, les artefacts et les conditions de non-évaluation.
- Maintenir les mesures et leurs paramètres exclusivement dans le moteur.

### Modifications de l’interface après publication

- Séparer les deux usages si deux profils sont retenus.
- N’exiger les groupes, la cible et les génotypes que pour les profils dont le
  manifeste les déclare nécessaires.
- Afficher clairement la population analysée, la fenêtre et les limites sans
  transformer un résultat technique en conclusion d’effet fondateur.

## Lot M6 — Séparer IBS et IBD

### Modifications à réaliser dans Effet_fondateur2

- **Décidé** — Publier des identifiants, contrats et artefacts distincts pour
  IBS et IBD ; les deux notions ne sont pas interchangeables.
- **Proposé** — Distinguer au minimum : IBS pair à pair, IBS centré sur
  l’haplotype fondateur et IBD explicite.
- Pour l’IBD explicite, publier les dépendances de phasage, les cartes, les
  chromosomes couverts, les contrôles qualité et les états de non-évaluation.
- Préciser que l’IBD seul ne prouve pas un effet fondateur.

### Modifications de l’interface après publication

- Remplacer la sélection historique `IBS_IBD` par des cartes séparées.
- Migrer les anciennes sélections vers un état « choix à revoir » ; ne jamais
  sélectionner silencieusement les deux nouvelles analyses.
- Adapter le document de préparation, l’aide, les résultats et le rapport pour
  conserver des conclusions séparées.
- Préserver la lecture des snapshots historiques contenant l’ancien identifiant.

## Lot M7 — ADMIXTURE et score de Shannon

### Modifications à réaliser dans Effet_fondateur2

- **Proposé** — Concevoir une analyse qualifiée avant toute implémentation dans
  l’interface active.
- **Ouvert** — Définir le but : structure interne, projection sur références ou
  les deux sous forme de profils séparés.
- Qualifier la version et la licence de l’outil, le choix de `K`, la validation
  croisée, les répétitions, les graines aléatoires et les panels compatibles.
- Définir dans le moteur le calcul du score de Shannon, son domaine
  d’interprétation et ses limites. Django ne doit pas le recalculer.
- Publier les artefacts, les incertitudes, les contrôles manuels et les motifs
  de non-évaluation.
- Interdire toute assimilation automatique à une origine géographique, une
  ethnie ou une conclusion clinique.

### Modifications de l’interface après publication

- Garder la carte désactivée jusqu’à disponibilité d’un profil qualifié et de
  références approuvées compatibles.
- Après qualification, générer ses besoins depuis le manifeste et proposer le
  panel de référence uniquement si le profil le requiert.
- Afficher le caractère exploratoire, les paramètres qualifiés et les limites
  d’interprétation dans l’aperçu et le rapport.

## Lot M8 — Effet fondateur composite

### Modifications à réaliser dans Effet_fondateur2

- **Décidé** — Conserver l’effet fondateur comme pipeline composite ; aucun
  résultat KING, PCA, ROH, LD, IBS ou IBD pris isolément ne le démontre.
- Publier la liste versionnée des profils et décisions qui composent le
  pipeline, ainsi que leurs dépendances et artefacts.
- Formaliser les décisions humaines, les preuves manquantes, les divergences et
  les états de non-évaluation dans le résultat final.

### Modifications de l’interface après publication

- Maintenir les cinq rubriques requises tant que le contrat composite ne change
  pas explicitement.
- Présenter les composantes, leurs états et leurs limites sans fabriquer un
  verdict unique à partir de résultats partiels.
- Enregistrer dans le plan résolu toutes les versions de profils, références,
  décisions et artefacts attendus.

## Adaptations transversales du web après les mises à jour moteur

1. Ajouter des objets versionnés pour la release moteur, le profil d’analyse et
   la compatibilité des références externes.
2. Valider côté serveur les analyses sélectionnées et la complétude de leurs
   entrées ; l’état désactivé d’un onglet dans le navigateur n’est pas une
   validation suffisante.
3. Compiler conditionnellement les contrats requis. Les métadonnées techniques
   neutres nécessaires à KING ou PCA ne doivent être créées que si le contrat
   moteur les autorise explicitement.
4. Conserver les anciens identifiants et schémas pour relire les snapshots et
   runs historiques.
5. Présenter distinctement `requis`, `facultatif`, `non requis`, `non qualifié`
   et `non disponible`.
6. Mettre à jour le centre d’aide, les captures, le document de préparation et
   les libellés de résultats après chaque profil publié.
7. Refuser toute release dont la version, la révision, le digest ou les schémas
   ne correspondent pas au profil qualifié.

## Ordre de réalisation proposé

| Ordre | Lot | Motif | État |
| ---: | --- | --- | --- |
| 0 | M0 — Catalogue de capacités | Stabiliser la frontière avant toute nouvelle fonction | À faire |
| 1 | M1 et M2 — KING et PCA | Publier les deux usages déjà les plus proches d’un mode autonome | À faire |
| 2 | M4 — Phasage autonome | Fournir une brique réutilisable par plusieurs analyses | À qualifier |
| 3 | M3 — ROH autonome | Séparer l’usage individuel du pipeline fondateur | À concevoir |
| 4 | M5 — LD local | Décider les modes régional et comparatif | Décision ouverte |
| 5 | M6 — IBS / IBD | Corriger l’ambiguïté de contrat et préparer la migration web | À concevoir |
| 6 | M7 — ADMIXTURE + Shannon | Nouvelle capacité nécessitant une qualification complète | Non implémenté |
| 7 | M8 — Effet fondateur | Publier le contrat composite final | Hors raccordement réel actuel |

## Contrôle de livraison d’une release moteur

### À fournir par Effet_fondateur2

- [ ] Version publiée, révision Git et digest d’image immuable.
- [ ] Manifeste de capacités et schémas publics empreintés.
- [ ] Documentation des entrées, sorties, limitations et décisions humaines.
- [ ] Tests unitaires et d’intégration sur données entièrement synthétiques.
- [ ] Tests de non-évaluation, d’échec partiel et de reprise idempotente.
- [ ] Inventaire des outils, versions, licences et références compatibles.
- [ ] Validation sécurité et absence de donnée ou secret dans les journaux.

### À réaliser ensuite dans AlleleFounder Web

- [ ] Enregistrer et qualifier la release sans importer de fonction privée.
- [ ] Adapter le catalogue et les règles de sélection de l’interface.
- [ ] Ajouter les migrations compatibles avec les objets historiques.
- [ ] Adapter le compilateur de snapshot et de plan résolu.
- [ ] Simuler le moteur dans les tests ordinaires ; ne lancer aucun outil réel.
- [ ] Tester rôles, autorisations et isolation entre deux organisations.
- [ ] Tester les erreurs, profils inconnus et références incompatibles.
- [ ] Mettre à jour l’aide, les aperçus, les rapports et `SESSION.md`.

## Registre de suivi

| Lot | Décision scientifique | Version moteur | Révision / digest | Adaptation web | Preuves de validation | État |
| --- | --- | --- | --- | --- | --- | --- |
| M0 | — | — | — | — | — | À faire |
| M1 | — | — | — | — | — | À faire |
| M2 | — | — | — | — | — | À faire |
| M3 | — | — | — | — | — | À faire |
| M4 | — | — | — | — | — | À faire |
| M5 | — | — | — | — | — | À faire |
| M6 | — | — | — | — | — | À faire |
| M7 | — | — | — | — | — | Non implémenté |
| M8 | — | — | — | — | — | Hors périmètre actuel |

## Définition de terminé

Un lot n’est terminé que lorsque le contrat moteur est publié et qualifié, que
la release est épinglée, que l’interface valide et présente ce contrat sans
dupliquer la science, que les migrations préservent l’historique, que les tests
synthétiques et de sécurité sont réussis et que la documentation des deux
dépôts est cohérente.

## Références

- [Intégration du moteur](docs/engine_integration.md)
- [Plan des corrections](docs/audit_corrections_plan.md)
- [Modèle de domaine](docs/domain_model.md)
- [Décisions d’architecture](docs/decisions.md)
- [Conventions d’interface](docs/ui/visual-guidelines.md)
- [Instructions du moteur](../Effet_fondateur2/AGENTS.md)
- [Présentation du moteur](../Effet_fondateur2/README.md)
- [Continuité du moteur](../Effet_fondateur2/SESSION.md)
- [Architecture du moteur](../Effet_fondateur2/docs/ui/allelefounder_architecture.html)
- [Infrastructure du moteur](../Effet_fondateur2/docs/ui/allelefounder_infrastructure.md)
- [Sécurité avant déploiement](../Effet_fondateur2/docs/security_predeployment.md)
