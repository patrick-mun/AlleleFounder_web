# Modèle métier initial

**Statut :** décidé et migré jusqu’à la qualification ACPA et sa matérialisation
dans les snapshots ; proposé pour les entités des lots suivants

**Principe :** le domaine web décrit la préparation et la traçabilité ; il ne
reproduit pas le modèle scientifique interne du moteur.

## 1. Vue des dépendances

```text
User ──< Membership >── Organization
                           │
                           ├──< Study ──1 TargetVariant
                           │      │
                           │      ├──< Family ──< Individual
                           │      │                  │
                           │      │                  ├──< BiologicalSample
                           │      │                  │       ├──< SampleExternalIdentifier
                           │      │                  │       └──< SampleSourceAssignment >── SourceFile
                           │      │                  └──0..1 TargetGenotypeEvidence
                           │      │
                           │      ├──< AnalyticalGroup ──< GroupMembership
                           │      └──< StudySnapshot ──< ResolvedAnalysisPlan ──< AnalysisRun
                           │                               │
                           │                               ├──< AnalysisStep
                           │                               └──< HumanDecision
                           │
                           ├──< AnalysisProfileVersion
                           ├──< ReferenceAssetVersion
                           ├──< EngineRelease
                           ├──< Artifact
                           └──< AuditEvent
```

`SourceFile`, `StudySnapshot`, `AnalysisRun`, `Artifact` et `AuditEvent` portent
également une relation directe vers `Organization` afin de rendre le filtrage
de sécurité explicite et vérifiable, même si l'organisation peut être retrouvée
par une autre relation.

## 2. Entités d'identité et d'autorisation

### User

- Identité applicative, adresse électronique normalisée et vérifiée, état du
  compte et préférences non sensibles.
- Ne porte aucun rôle global donnant implicitement accès aux études.
- Un compte peut appartenir à plusieurs organisations.

### Organization

- Frontière de tenant et de gouvernance.
- Possède un identifiant public opaque, un nom, un état et des paramètres non
  secrets.
- La suppression physique n'est pas prévue dans le premier produit ; une
  désactivation conserve l'audit et bloque les nouveaux accès.

### Membership

- Joint `User` et `Organization` avec un rôle parmi `ADMIN`, `ANALYST`,
  `REVIEWER`, `READER` et un état d'invitation/activation.
- Unicité `(organization, user)`.
- Toute modification de rôle produit un événement d'audit.
- La séparation des tâches « auteur d'une proposition / relecteur » est une
  règle de service, pas un nouveau rôle implicite.

## 3. Constitution d'une étude

### Study

- Appartient à une organisation et possède un code métier unique dans celle-ci.
- Contient le contexte, l'assemblage, le statut de brouillon et une révision
  courante.
- Une étude gelée reste consultable ; une correction crée une nouvelle révision
  et un nouvel instantané.

### TargetVariant

- Relation un-à-un avec `Study` pour le périmètre autosomique mono-variant V2.
- Conserve gène, chromosome, position en `bp`, REF, ALT, assemblage, transcrit,
  HGVS optionnels et identifiants.
- Conserve séparément la validation interne de la cible : statut, méthode
  (Sanger, TaqMan ou analyse équivalente), date et référence interne
  facultative. Cette validation est obligatoire avant compilation.
- Les sources externes de référence ou d'annotation sont facultatives. Une
  variante nouvelle, privée ou non répertoriée reste une cible valide.
- Aucune valeur de cible n'est codée dans le logiciel.
- Les études multi-variants, mitochondriales, X/Y ou structurales exigent un
  nouveau contrat ; elles ne seront pas introduites par des champs ambigus.

### Family

- Appartient à une étude ; `family_code` devient le futur `FID` après validation
  et échappement déterministe.
- Unicité `(study, family_code)`.
- Un contrôle non apparenté est une famille unitaire, ce qui évite un second
  modèle de participant.

### Individual

- Appartient à une famille et, par elle, à une étude et une organisation.
- Possède un `individual_code` stable, un futur `IID`, le sexe selon le
  vocabulaire du moteur, un statut clinique descriptif et les métadonnées de
  lot nécessaires au contrat.
- `father` et `mother` sont optionnels et doivent référencer des individus de la
  même famille ; une personne ne peut être son propre ancêtre.
- Unicité de `individual_code` et du couple futur `(FID, IID)` dans l'étude.
- Le statut clinique et le groupe analytique ne sont jamais une source de
  génotype ou d’identité d’échantillon.

**Décidé au lot 3 :** `Study`, `TargetVariant`, `Family` et `Individual` sont
implémentés dans l’application `studies`. `Individual` conserve aussi une
relation directe vers `Study` afin que PostgreSQL garantisse l’unicité de
`sample_id` dans l’étude ; le service vérifie systématiquement que cette étude
est celle de la famille. Un `StudyRevisionEvent` minimal conserve l’auteur,
l’action, la date et le numéro de chaque révision sans recopier la charge
métier.

**Transition engagée après audit :** la correction 1 introduit
`BiologicalSample` en parallèle et recopie la valeur publique existante sans
modifier `Individual.sample_id`. Depuis la correction 2, les services métier
créent ou synchronisent obligatoirement l’échantillon principal et l’interface
permet d’enregistrer ses références externes sans fichier. La valeur historique
reste dupliquée dans `Individual.sample_id` pendant la compatibilité. Un
individu peut posséder plusieurs échantillons, même si un seul échantillon
principal actif est autorisé au premier gel.

### BiologicalSample et SampleExternalIdentifier

- `BiologicalSample` appartient à un individu et porte le `sample_id` unique
  dans l’étude.
- `SampleExternalIdentifier` conserve une référence typée de laboratoire, de
  tube, de plaque, de puits ou de système historique, avec son émetteur, son
  auteur et sa date d’enregistrement.
- Une référence externe active est unique dans une étude pour un triplet type,
  émetteur et valeur. Plusieurs références distinctes peuvent décrire le même
  échantillon.
- Une référence externe peut proposer un rapprochement avec un fichier, mais
  elle ne remplace jamais `sample_id` et ne valide jamais seule l’association.

### AnalyticalGroup et GroupMembership

- Un groupe appartient à une étude et possède un `group_code` stable compatible
  avec `GROUP_LABEL`, une version, un libellé et un rôle analytique explicite :
  étudié, témoin indépendant, descriptif ou exclu.
- Une version commence en brouillon, devient approuvée après confirmation
  humaine et devient remplacée seulement lorsque sa version suivante est
  approuvée. Une version approuvée n’est jamais modifiée sur place.
- Une appartenance relie explicitement un échantillon à une version. Le service
  vérifie l’organisation, l’étude et l’égalité entre `group_code` et le
  `Individual.group_label` historique sans déduire le rôle de cette égalité.
- Le rôle témoin n’est jamais déduit du statut clinique, du génotype ou du nom
  libre du groupe.
- L’import groupé de témoins accepte un registre synthétique borné contenant
  `FID`, `IID`, `SAMPLE_ID`, et facultativement le sexe et une référence de
  laboratoire. Chaque témoin devient une famille unitaire ; aucune colonne de
  statut clinique ou de génotype n’est acceptée.
- `control_group_labels` est la liste triée des `group_code` des seules versions
  approuvées portant le rôle témoin indépendant. Les panels externes n’entrent
  jamais dans cette liste par le registre local.

## 4. Sources et preuves

### SourceFile

- Représente un fichier génétique copié vers un stockage géré : backend, clé opaque,
  empreinte SHA-256, taille, type déclaré/détecté, état de validation et niveau
  de sensibilité.
- Ne contient ni chemin absolu fourni par l'utilisateur, ni blob en base.
- Le navigateur sélectionne le fichier sur le poste utilisateur et transmet son
  contenu par flux ; le chemin local n'est jamais fourni au serveur.
- Le stockage calcule la taille et l’empreinte SHA-256 pendant la copie.
- La progression `UPLOADED`, `STORAGE_VERIFIED`, `SECURITY_SCANNED`,
  `FORMAT_RECOGNIZED`, `CONTENT_PARSED`, `SAMPLE_CONSISTENT` puis
  `ACCEPTED_FOR_SNAPSHOT` reste distincte du statut de stockage historique.
- `SourceQualificationEvent` conserve chaque réussite ou échec, son acteur, un
  code stable et un message sûr sans recopier de génotype ni d’identité.
- La qualification structurelle vérifie l’UTF-8, les métadonnées ChAS, les
  colonnes ACPA obligatoires, l’assemblage et la présence de lignes. Elle ne
  reproduit aucun contrôle scientifique du moteur.

### SampleSourceAssignment

- Association explicite entre un `BiologicalSample` et un `SourceFile`.
- Cardinalité initiale : zéro ou une source principale active par échantillon,
  et une source active affectée à au plus un échantillon dans une étude.
- Conserve l’acteur, la date, la méthode, l’état de confirmation et les
  références ayant produit une éventuelle proposition.
- Le rattachement peut être préparé depuis la fiche de l’échantillon ou depuis
  un téléversement groupé. Une proposition automatique exige toujours une
  confirmation humaine.
- Un remplacement désactive l'association antérieure sans modifier le fichier
  ou l'historique.

**Transition livrée avec la correction 3 :** `SampleSourceAssignment` porte les
états `UNASSIGNED`, `PENDING_CONFIRMATION`, `CONFIRMED` et `CONFLICT`, la méthode
de proposition, la référence externe éventuellement détectée, les acteurs et
dates, ainsi que la filiation d’un remplacement et le motif d’une désactivation.
Une affectation confirmée active est unique par échantillon et une source ne
possède qu’une affectation active. `IndividualSource` reste le pont historique
temporaire : il est créé après confirmation humaine afin que les preuves,
snapshots et runs existants restent lisibles sans réécriture.

**Transition livrée avec la correction 5 :** une affectation confirmée ne peut
alimenter un nouveau gel qu’après `ACCEPTED_FOR_SNAPSHOT`. Le contenu ne fournit
pas une identité implicite : l’état `SAMPLE_CONSISTENT` atteste la confirmation
humaine déjà enregistrée, et non une déduction depuis le fichier.

### TargetGenotypeEvidence

- Relation actuellement zéro-ou-un active par individu et par révision
  d’étude. Dans la cible, la preuve référence aussi le `BiologicalSample` sur
  lequel la mesure a été réalisée.
- Contient le génotype diploïde explicite (`REF/REF`, `REF/ALT`, `ALT/ALT` ou
  valeur manquante autorisée par le contrat), l’échantillon source, la méthode
  de mesure, la date, le statut de vérification et l'acteur.
- La provenance clinique ou le groupe sont interdits comme origine.
- Les anciennes preuves ne sont pas écrasées : une correction crée une nouvelle
  version et invalide les aperçus non gelés concernés.

**État livré au lot 4 puis corrigé :** `SourceFile`, `IndividualSource`,
`SampleSourceAssignment` et `TargetGenotypeEvidence` sont implémentés dans
l’application `evidence` avec
une relation directe vers l’organisation et l’étude. Le blob reste dans le
stockage géré et hors de PostgreSQL. Le dépôt individuel et le dépôt multiple
utilisent le même rapprochement ; aucune proposition n’est utilisable avant
confirmation. Une preuve cible référence encore le pont historique actif et
n’accepte que les deux allèles de la cible définie pour l’étude.

## 5. Gel et analyses

### StudySnapshot

- Capture immuable d'une révision complète de l'étude.
- Conserve la version du contrat, les empreintes des objets sources, les
  artefacts compilés, le résultat de validation et l'approbation de gel.
- Une seule charge canonique produit toujours les mêmes octets compilés ; les
  fichiers texte imposent encodage UTF-8, ordre des lignes et fin de ligne.
- États décidés au lot 5 : `CANDIDATE` puis `APPROVED`. Une modification après
  l'aperçu empêche l'approbation et impose la préparation d'un nouveau candidat.
- PostgreSQL ne conserve que les métadonnées, références opaques, tailles et
  empreintes. Les fichiers compilés et le manifest restent dans le stockage
  privé ; les sources ACPA sont épinglées par individu, identifiant opaque et
  SHA-256 sans recopier leur contenu en base.
- Les nouveaux candidats recopient dans leur stockage privé une matérialisation
  UTF-8 tabulée réellement vérifiée. Le manifest lie son empreinte et sa taille
  à celles du blob original et à l’affectation confirmée. Les lignes historiques
  de `SnapshotSource` restent valides avec ces nouveaux champs laissés vides.
- Un instantané approuvé n'est jamais modifié. Tout changement produit un nouvel
  instantané.

### AnalysisRun

- Un nouveau run référence exactement un `ResolvedAnalysisPlan` approuvé,
  lequel référence un unique snapshot approuvé. La relation directe au
  snapshot reste conservée pour la lecture et la compatibilité des runs
  historiques ; leur nouveau champ plan reste nul et n’est jamais réécrit.
- Conserve initiateur, état, dates, identifiant de run moteur, version du paquet,
  révision Git, digest de l'image scientifique et empreinte de configuration.
- États décidés au lot 6 : `QUEUED`, `RUNNING`, `FAILED`, `BLOCKED` et
  `SUCCEEDED`. L'état `BLOCKED` n'est ni un échec scientifique ni un succès.
- Conserve une clé de lancement idempotente, un identifiant de corrélation et
  le scénario synthétique employé. Les valeurs de version moteur et digest
  indiquent explicitement `not-executed` dans ce lot.
- `CANCELLED` reste interdit tant qu'un protocole worker/moteur sûr n'existe
  pas ; l'interface ne propose aucune annulation fictive.

### AnalysisProfileVersion, ReferenceAssetVersion et EngineRelease

- `AnalysisProfileVersion` publie un graphe d’étapes immuable, ses paramètres,
  ses dépendances et les modifications autorisées à l’analyste. La publication
  exige un graphe fermé, acyclique et cohérent avec les étapes de la
  configuration de base, puis calcule une empreinte canonique.
- `ReferenceAssetVersion` publie un panel, une carte ou une autre référence
  externe avec assemblage, usage, licence, empreintes et compatibilités.
- Son cycle explicite est `DRAFT`, `QUALIFIED`, `PUBLISHED`, puis éventuellement
  `WITHDRAWN`. La qualification fige les métadonnées et le manifest ; la
  publication fige la matrice exacte vers `ProfileEngineCompatibility`.
- Les fichiers constitutifs portent nom sûr, type média, taille, SHA-256 et clé
  logique. Une URL ou un chemin physique n’appartient ni au modèle publié ni à
  la résolution proposée à l’analyste.
- `EngineRelease` identifie paquet, révision, schémas publics, digest de
  l’image scientifique, adaptateur et versions des outils externes.
- `ProfileEngineCompatibility` déclare exactement le profil, la release et
  l’assemblage compatibles. Une release ne peut être qualifiée sans au moins
  une compatibilité vers un profil publié.
- Les versions publiées ou qualifiées sont immuables. Leur retrait les exclut
  des nouveaux plans sans supprimer leur contenu, leur empreinte ou leur
  matrice de compatibilité.
- Les paramètres analyste sont limités à des chemins
  `stages.<étape>.parameters.<paramètre>` déclarés, typés et bornés. Les outils,
  politiques interdites, chemins et commandes ne sont pas modifiables par ce
  mécanisme.

### ResolvedAnalysisPlan

- Combine un snapshot de données, un profil publié, des options autorisées,
  des références publiées et une release moteur compatible.
- Conserve le `pipeline.yaml` résolu et les empreintes de toutes ses entrées.
- Devient immuable à l’approbation ; tout changement crée un nouveau plan et
  un nouveau run.
- Les décisions `REGISTRY`, `ASSIGNMENTS`, `GROUPS` et `PLAN` épinglent chacune
  l’empreinte affichée, le verdict, le relecteur, son rôle et la date. La
  décision du plan n’est possible qu’après les trois approbations préalables.
- La séparation des tâches interdit à l’auteur du plan de l’approuver. Un refus
  ferme le candidat et impose la préparation d’un nouvel objet.

### AnalysisStep

- Représente fidèlement une étape déclarée dans le manifest du moteur.
- Unicité `(analysis_run, engine_stage_id)`.
- Conserve état moteur, criticité, tentative, signature, dates, code d'erreur et
  références aux audits. Les sorties brutes ne sont pas recopiées en colonnes
  métier.
- `NOT_EVALUATED` est distinct de `SUCCEEDED` et de `SKIPPED`.

### AnalysisAttempt et AnalysisTask

- `AnalysisAttempt` conserve chaque prise en charge commencée, son numéro, son
  identifiant de livraison, son état et un diagnostic filtré.
- `AnalysisTask` est le message durable minimal du prototype. Il ne contient
  aucune donnée génétique : seulement la relation interne vers le run, l'état
  de livraison et un bail temporaire.
- La création du run et de la tâche est atomique dans PostgreSQL. Un worker
  séparé utilise `SELECT … FOR UPDATE SKIP LOCKED`; un bail expiré remet la
  tâche en file après perte ou redémarrage du worker.
- La file PostgreSQL est **décidée** pour le prototype synthétique. Le broker
  institutionnel de préproduction reste **ouvert** avec la DSI et devra
  préserver la même sémantique idempotente.

### HumanDecision

- Porte le type de décision déclaré par le contrat moteur, l'objet exact revu,
  son empreinte, le verdict, le rôle du relecteur, la date et une justification
  structurée.
- Une décision n'est valide que pour l'empreinte affichée au relecteur.
- Le premier produit n'a pas de verdict générique « forcer ».
- Selon la politique à valider, l'auteur de la proposition ne peut pas approuver
  sa propre décision sensible.

## 6. Artefacts et audit

### Artifact

- Métadonnée d'un objet stocké : organisation, propriétaire logique, type,
  taille, SHA-256, classe de sensibilité, clé opaque, version de contrat et état
  de publication.
- Un artefact n'est téléchargeable qu'après autorisation serveur et émission
  d'un accès court, ou diffusion contrôlée par Django.
- Un fichier présent dans le stockage mais non publié par un contrat n'est pas
  un artefact scientifique.

### AuditEvent

- Journal append-only d'une action importante : acteur technique, organisation,
  action, type et identifiant opaque de cible, résultat, date, adresse réseau
  réduite selon politique et identifiant de corrélation.
- Ne contient aucun génotype, identité de participant, contenu de fichier,
  secret ou journal scientifique brut.
- Les événements de sécurité et les audits scientifiques restent liés mais ne
  sont pas confondus.

## 7. Invariants transversaux

1. Toute lecture ou écriture d'un objet tenanté vérifie l'organisation.
2. Un `StudySnapshot` et un `AnalysisRun` appartiennent à la même organisation
   que l'étude source.
3. Dans la cible, un run ne peut référencer qu’un plan approuvé construit
   depuis un instantané `APPROVED`.
4. Toute décision référence une empreinte immuable et un contrat connu.
5. Une source génétique active n'est jamais partagée silencieusement entre deux
   échantillons.
6. Une preuve de génotype est explicite et indépendante du statut clinique.
7. Les suppressions métier sensibles sont logiques ; les politiques de purge
   physique restent à définir avec le cadre institutionnel.
8. Les transitions d'état passent par des services explicites et sont testées.
9. Le nom d’un fichier n’est jamais une identité d’échantillon.
10. Un panel externe n’est jamais modélisé comme un groupe de témoins locaux.

## 8. Points ouverts non bloquants pour les premières migrations

- Durées de conservation et processus de purge : à arbitrer avec DSI, DPO et
  juridique avant données réelles.
- Politique exacte de double contrôle pour chaque type de décision : à fermer
  avant le lot 8.
- Vocabulaires d'affichage clinique : le stockage doit rester aligné sur les
  vocabulaires V2, sans conversion implicite.
- Historique temporel générique ou tables de versions ciblées : commencer par
  des versions ciblées pour les preuves et instantanés, réévaluer après le lot 4.
