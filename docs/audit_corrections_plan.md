# Plan correctif issu de l’audit fonctionnel

**Statut :** orientation fonctionnelle décidée, corrections 1 à 6 implémentées

**Date de consolidation :** 9 décembre 2026

**Portée :** préparation des données et de la configuration nécessaires au
démarrage reproductible du moteur `Effet_fondateur2`. Ce document ne modifie
aucune méthode scientifique du moteur.

## 1. Conclusion de l’audit

Le parcours actuel en sept étapes sait constituer et geler un premier dossier
synthétique, mais il ne suffit pas encore à préparer une analyse scientifique
complète. Les principaux écarts sont :

- le rattachement actuel relie directement un fichier source à un individu,
  alors qu’un laboratoire peut employer ses propres références et noms de
  fichiers ;
- les témoins locaux ne possèdent pas de rôle analytique explicite ni de
  parcours d’import en masse ;
- la validation actuelle des sources ne démontre pas encore qu’un contenu est
  un fichier ACPA exploitable ;
- `pipeline.yaml` n’est pas encore construit depuis un profil d’analyse
  versionné et un ensemble de références externes approuvées ;
- le gel actuel ne porte pas encore toutes les approbations attendues par le
  moteur ;
- le lancement du lot 6 reste simulé ;
- les décisions KING/PCA produites pendant un run ne disposent pas encore du
  cycle complet de proposition, approbation et nouvelle exécution.

Le raccordement réel du lot 7 est bloqué tant que les corrections 1 à 8 de la
section 11 ne sont pas terminées sur des données synthétiques.

## 2. Parcours cible

Le parcours cible comporte onze responsabilités. Elles peuvent être regroupées
visuellement, mais leurs données et validations restent distinctes.

1. **Contexte** : étude, organisation et assemblage.
2. **Cible** : variation autosomique et validation interne documentée.
3. **Familles, individus et échantillons** : `FID`, `IID`, `sample_id`,
   filiations et références externes connues.
4. **Groupes analytiques** : familles étudiées, porteurs, témoins indépendants,
   groupes descriptifs et exclusions.
5. **Sources ACPA** : téléversement individuel ou groupé, puis rapprochement
   explicite fichier–échantillon.
6. **Génotypes cibles** : preuves explicites et sourcées.
7. **Vérification des données** : complétude, conflits et validation des
   formats.
8. **Profil d’analyse** : version publiée du graphe d’étapes et paramètres
   autorisés.
9. **Références externes** : panels et cartes compatibles sélectionnés dans un
   catalogue approuvé.
10. **Approbations** : registre des échantillons, groupes, associations et
    configuration résolue.
11. **Gel et lancement** : instantané immuable, plan d’analyse immuable et run.

Les étapes déjà présentes sont conservées lorsqu’elles portent la même
responsabilité. Leur numérotation pourra évoluer pendant la transition ; les
URLs et snapshots historiques ne doivent pas être réécrits.

## 3. Identités à ne plus confondre

### Individual

La personne participant à l’étude. Elle porte la famille, la filiation et les
métadonnées descriptives permises, mais pas le fichier de laboratoire.

### BiologicalSample

L’échantillon biologique analysé. Il appartient à un individu et porte le
`sample_id` stable de l’étude. Un individu peut avoir plusieurs échantillons,
même si le premier parcours n’en autorise qu’un actif au gel.

### SampleExternalIdentifier

Une référence connue hors de l’étude : numéro de laboratoire, tube, plaque,
puits, ancien identifiant ou identifiant d’un système source. Elle est typée,
attribuée à un émetteur et ne remplace jamais le `sample_id`.

### SourceFile

Le fichier reçu et conservé dans le stockage géré. Il garde son nom original,
sa taille, son empreinte, son type déclaré et son type détecté. Son nom n’est
jamais utilisé comme preuve d’identité.

### SampleSourceAssignment

Le rapprochement versionné entre un `SourceFile` et un `BiologicalSample`. Il
conserve la méthode de rapprochement, l’auteur de la confirmation, la date,
l’état et la justification d’un éventuel remplacement.

## 4. Téléversement et rapprochement des sources ACPA

Deux entrées d’interface alimentent le même service métier.

### Depuis un échantillon

Pour une petite étude, l’utilisateur peut téléverser une source depuis la
fiche de l’échantillon. L’échantillon est présélectionné, mais l’association
reste visible et doit être confirmée.

### Téléversement groupé

Pour une cohorte ou des témoins, l’utilisateur peut téléverser plusieurs
fichiers sans les renommer. Une table de rapprochement affiche :

- le nom original et l’empreinte du fichier ;
- les références éventuellement détectées dans le nom ou le contenu ;
- la famille, l’individu et l’échantillon proposés ;
- l’origine de la proposition ;
- l’état `NON_ASSOCIÉ`, `À_CONFIRMER`, `CONFIRMÉ` ou `CONFLIT` ;
- l’action et l’auteur de la confirmation.

Une égalité avec une référence externe peut produire une proposition, jamais
une association silencieuse. Le statut clinique, le groupe analytique et le
génotype cible sont interdits comme critères de rapprochement.

Les contrôles bloquants au gel sont :

- fichier principal sans échantillon ;
- échantillon requis sans fichier accepté ;
- même fichier actif affecté à plusieurs échantillons ;
- plusieurs fichiers principaux actifs pour le même échantillon sans contrat
  explicite ;
- contenu dupliqué sous plusieurs noms sans résolution ;
- association non confirmée ou fichier remplacé depuis sa confirmation.

## 5. Validation des sources

Les états de stockage et de validation scientifique ne doivent pas être
confondus. La progression minimale est :

1. `UPLOADED` : flux reçu dans le stockage géré ;
2. `STORAGE_VERIFIED` : taille et empreinte relues ;
3. `SECURITY_SCANNED` : contrôle de sécurité effectué selon l’environnement ;
4. `FORMAT_RECOGNIZED` : format et encodage reconnus ;
5. `CONTENT_PARSED` : structure ACPA lisible ;
6. `SAMPLE_CONSISTENT` : références du contenu compatibles avec l’affectation ;
7. `ACCEPTED_FOR_SNAPSHOT` : source autorisée pour la compilation.

Une extension `.txt`, `.tsv` ou `.csv` ne suffit pas à reconnaître un format.
Un changement d’extension n’est pas une conversion. Toute matérialisation vers
le format attendu par le moteur doit être déterministe, testée, conservée dans
le manifeste et liée à l’empreinte de la source originale.

## 6. Témoins locaux et groupes analytiques

Un témoin local est un participant de l’étude avec son propre échantillon et
sa propre source. Il peut être représenté par une famille unitaire lorsque le
contrat moteur exige `FID` et `IID`.

L’étude définit des groupes versionnés et des appartenances explicites. Le
rôle analytique minimal distingue :

- groupe étudié ou familles porteuses ;
- témoins indépendants ;
- groupe descriptif sans rôle comparatif ;
- exclusion de l’analyse principale.

Le compilateur produit `control_group_labels` depuis ces rôles approuvés. Il ne
les déduit jamais d’un libellé libre, du phénotype ou d’un génotype `REF/REF`.

## 7. Panels et références externes

Les panels comme 1000 Genomes ne sont pas des témoins locaux et ne sont pas
créés comme individus dans l’étude. Ils servent, selon leur contrat, au
phasage, à la PCA externe, à l’ascendance, aux comparaisons de fond ou à l’IBD.

Un `ReferenceAssetVersion` publié décrit au minimum :

- le nom, la version et l’assemblage ;
- le type d’usage autorisé ;
- les populations et la liste/version des échantillons ;
- les fichiers constitutifs et leurs empreintes ;
- la licence et les conditions d’emploi ;
- la compatibilité avec une version du moteur et un profil d’analyse ;
- l’emplacement logique résolu par l’infrastructure.

L’analyste sélectionne une version approuvée dans un catalogue. Il ne fournit
pas une URL, un chemin hôte ou un panel arbitraire au moment du lancement. Un
nouveau panel suit une procédure administrative de qualification et de
publication.

## 8. Profil, version moteur et plan résolu

### AnalysisProfileVersion

Version immuable et publiée du graphe d’étapes, de leurs paramètres, de leurs
dépendances et des modifications autorisées à l’analyste. Le profil déclare
les assemblages, références et versions moteur compatibles.

### EngineRelease

Version qualifiée du moteur : paquet, révision source, schémas publics, digest
de l’image scientifique, adaptateur et inventaire d’outils externes.

### ResolvedAnalysisPlan

Objet immuable obtenu en combinant :

- un `StudySnapshot` approuvé ;
- un `AnalysisProfileVersion` publié ;
- les options explicitement autorisées ;
- les `ReferenceAssetVersion` sélectionnés ;
- un `EngineRelease` compatible ;
- la résolution d’infrastructure sans exposer de chemin sensible.

`AnalysisRun` doit référencer ce plan, et pas seulement le snapshot. Le
`pipeline.yaml` final appartient au plan résolu et doit activer un graphe
complet dont les dépendances et artefacts sont fermés.

## 9. Approbations et décisions pendant un run

Avant lancement, les approbations portent sur des empreintes exactes :

- registre `FID`/`IID`/`sample_id` ;
- associations fichier–échantillon ;
- groupes et rôle des témoins ;
- preuves de génotype cible ;
- configuration résolue, références et version moteur.

Une politique de séparation des tâches interdit l’auto-approbation pour les
décisions sensibles définies par l’organisation.

Lorsqu’un premier run produit une proposition KING ou PCA :

1. le moteur publie l’artefact et son empreinte ;
2. le reviewer approuve ou refuse exactement cette proposition ;
3. la décision immuable est compilée dans un nouveau plan ;
4. un nouveau run est créé avec une filiation vers le run producteur.

Un run et sa configuration ne sont jamais modifiés en place. Tant que le
moteur ne publie pas de contrat formel de continuation partielle, la nouvelle
exécution recommence déterministiquement les étapes nécessaires.

## 10. Responsabilités

### Analyste

- constitue l’étude, les individus, les échantillons et les groupes ;
- confirme ou corrige les rapprochements de sources autorisés ;
- choisit un profil et des références déjà publiés et compatibles ;
- revoit la configuration résolue avant sa demande d’approbation.

### Relecteur

- approuve le registre, les associations, les groupes et le plan sur leurs
  empreintes exactes ;
- statue sur les propositions KING/PCA sans modifier les artefacts ;
- ne peut pas approuver sa propre proposition lorsque la politique impose la
  séparation des tâches.

### Administrateur de la plateforme

- qualifie et publie les profils, releases moteur et références externes ;
- ne reçoit pas, par ce rôle global, un accès implicite aux études d’une
  organisation ;
- retire une version du catalogue pour les nouveaux plans sans altérer les
  plans et runs historiques.

### Infrastructure

- résout les emplacements, commandes, images, JAR, caches et ressources depuis
  les identifiants approuvés ;
- vérifie les empreintes et compatibilités avant exécution ;
- n’invente aucun choix scientifique à la place de l’analyste ou du relecteur.

L’interface n’affiche que les combinaisons déclarées compatibles. Elle ne doit
pas promettre un parcours complet GRCh37 ou GRCh38 si le profil, les panels ou
la release moteur nécessaires ne sont pas tous qualifiés.

## 11. Ordre de mise en œuvre

### Correction 1 — figer les contrats et la compatibilité historique

- Ajouter `BiologicalSample` en parallèle de `Individual.sample_id`, sans
  supprimer ni réécrire `IndividualSource`.
- Migrer les données synthétiques existantes vers un échantillon principal
  actif par individu, en conservant la valeur publique de `sample_id`.
- Ajouter des tests de lecture des snapshots historiques.

**Sortie :** modèle cible et migration aller/retour validés sur une copie de la
base synthétique.

**État :** implémentée le 9 décembre 2026. La migration
`studies.0003_biological_samples_compatibility` crée le modèle parallèle,
effectue le backfill réversible et conserve les liens historiques vers
`Individual`. L’interface et les services continuent temporairement à utiliser
`Individual.sample_id` jusqu’à la correction 2.

### Correction 2 — introduire les échantillons et références externes

- Créer `SampleExternalIdentifier` et rendre `BiologicalSample` accessible aux
  services métier.
- Déplacer progressivement la responsabilité de `sample_id` vers
  l’échantillon sans changer sa valeur publique ni laisser de nouvel individu
  sans échantillon principal.
- Corriger l’étape 3 et ajouter le raccourci facultatif de téléversement.

**Sortie :** une famille, un individu et son échantillon peuvent être créés
sans fichier ; les identifiants restent uniques et auditables.

**État :** implémentée le 9 décembre 2026. La migration
`studies.0004_sampleexternalidentifier` ajoute les références externes typées,
leur émetteur et leur auteur. Les services de création et de modification
créent ou synchronisent systématiquement l’échantillon principal. L’étape 3
accepte une référence externe facultative et n’impose plus de source ACPA ; le
téléversement depuis la fiche reste un raccourci facultatif. Le rattachement
historique `IndividualSource` est conservé jusqu’à la correction 3.

### Correction 3 — remplacer le rattachement direct des sources

- Créer `SampleSourceAssignment` avec historique et états.
- Ajouter le téléversement groupé et la table de rapprochement.
- Détecter les doublons, conflits et associations devenues obsolètes.

**Sortie :** les sources d’une cohorte synthétique sont rapprochées sans
renommage préalable et sans déduction silencieuse.

**État :** implémentée le 9 décembre 2026. La migration
`evidence.0005_samplesourceassignment` reprend les liens historiques vers des
affectations confirmées sans modifier `IndividualSource`, `SnapshotSource` ou
les runs existants. Les dépôts depuis une fiche et les dépôts groupés créent
désormais une affectation non associée, à confirmer ou en conflit. Seule une
confirmation humaine crée le pont `IndividualSource` encore consommé par les
snapshots historiques. Une égalité exacte entre le nom de base du fichier et
une `SampleExternalIdentifier` active produit uniquement une proposition. Les
doublons de contenu, ambiguïtés, remplacements et désactivations restent
explicites et datés.

### Correction 4 — créer les groupes analytiques et les témoins

- Ajouter groupes versionnés, rôles et appartenances.
- Permettre l’import groupé de témoins et de leurs échantillons.
- Produire explicitement `control_group_labels`.

**Sortie :** le registre distingue les témoins locaux des références externes
et interdit toute inférence depuis le statut clinique.

**État :** implémentée le 9 décembre 2026. `AnalyticalGroup` conserve un code
`GROUP_LABEL` stable, un rôle explicite et des versions brouillon, approuvée ou
remplacée ; `GroupMembership` relie chaque version aux échantillons de l’étude.
Une version approuvée est immuable et seule l’approbation de sa remplaçante la
rend historique. L’import CSV borné crée des témoins synthétiques comme
familles unitaires et refuse les colonnes cliniques ou de génotype. Le
compilateur ne produit `control_group_labels` que depuis les groupes témoins
approuvés, sans modifier les snapshots déjà stockés.

### Correction 5 — qualifier réellement les sources et recompiler le snapshot

- Implémenter les états de validation ACPA et leurs diagnostics sûrs.
- Ne matérialiser un format moteur qu’après conversion explicite validée.
- Refaire `samples.tsv`, le répertoire de sources et le manifest depuis les
  associations confirmées.

**Sortie :** golden files déterministes, validation de contenu et vérification
des empreintes réussies ; aucune simple substitution d’extension.

**État :** implémentée le 9 décembre 2026. La migration
`evidence.0006_source_qualification` ajoute la progression explicite, les
diagnostics sûrs et un historique append-only. Une qualification relit le blob,
reconnaît le contrat ChAS ACPA public, exige une affectation confirmée et
n’enregistre aucun appel génétique. La migration
`snapshots.0002_materialized_sources` laisse les gels historiques inchangés ;
les nouveaux candidats utilisent uniquement les `SampleSourceAssignment`
confirmées et acceptées, matérialisent les octets UTF-8 tabulés sous `sources/`
et lient dans le manifest les empreintes originale et matérialisée.

### Correction 6 — publier les profils d’analyse et versions moteur

- Créer `AnalysisProfileVersion` et `EngineRelease`.
- Vérifier la fermeture des dépendances du graphe d’étapes.
- Restreindre les paramètres modifiables par l’analyste.

**Sortie :** un profil publié et une release moteur qualifiée produisent une
configuration complète sur données synthétiques.

**État :** implémentée le 9 décembre 2026. `AnalysisProfileVersion` publie une
configuration de base, un graphe fermé et acyclique, les assemblages pris en
charge et une liste blanche de paramètres analyste typés et bornés.
`EngineRelease` conserve paquet, révision Git complète, digest OCI, empreinte
des schémas publics, adaptateur et inventaire des outils. La compatibilité
profil–release–assemblage est explicite. Publication, qualification et retrait
sont transactionnels, auditables et conservent les empreintes historiques ; le
résolveur synthétique refuse toute section ou option non autorisée. Aucun
profil ni release réels ne sont prépubliés par la migration.

### Correction 7 — publier le catalogue de références externes

- Créer `ReferenceAssetVersion` et son cycle de qualification.
- Ajouter les compatibilités assemblage/profil/moteur.
- Proposer uniquement les versions compatibles à l’analyste.

**Sortie :** aucune URL ou chemin arbitraire n’entre dans le formulaire de
lancement ; les empreintes des références sont résolues et enregistrées.

**État :** implémentée le 9 décembre 2026. `ReferenceAssetVersion` distingue
qualification, publication et retrait non destructif. Chaque version conserve
usage, assemblage, population, liste d’échantillons versionnée, licence,
fichiers constitutifs, emplacements logiques et empreintes canoniques. Une
publication exige au moins une compatibilité exacte vers un triplet
profil–release–assemblage encore qualifié. Le filtre analyste n’expose que ces
versions compatibles ; aucune URL ni aucun chemin libre n’entre dans ce
contrat. Aucun panel réel n’est prépublié par la migration.

### Correction 8 — créer le plan résolu et les approbations

- Créer `ResolvedAnalysisPlan` et l’écran de revue.
- Séparer snapshot de données et plan de calcul.
- Ajouter approbation du registre, des associations, des groupes et du plan.

**Sortie :** un run ne peut être demandé que depuis un plan immuable, complet,
compatible et approuvé.

**État :** implémentée le 9 décembre 2026. `ResolvedAnalysisPlan` sépare le
snapshot approuvé de la configuration calculée, épingle profil, release,
références, options autorisées et documents canoniques, puis conserve les
empreintes du registre, des affectations, des groupes, de la configuration et
du plan complet. Un relecteur distinct de l’analyste décide immuablement sur
chaque SHA-256 exact ; le plan complet ne peut être approuvé qu’après les trois
revues préalables. Les nouveaux runs exigent ce plan approuvé. Le champ ajouté
à `AnalysisRun` reste nullable uniquement pour préserver les runs historiques.

### Correction 9 — raccorder le moteur réel

- Remplacer l’adaptateur simulé par l’adaptateur worker épinglé.
- Exécuter les validateurs publics, puis la CLI sans shell.
- Importer manifest, audits et artefacts en vérifiant leurs empreintes.

**Sortie :** un run scientifique synthétique est reproductible hors du
processus HTTP et expose une provenance complète.

### Correction 10 — gérer les décisions intermédiaires et les relances

- Importer les propositions KING/PCA et leurs artefacts.
- Faire approuver les empreintes par un reviewer autorisé.
- Créer un nouveau plan et un nouveau run liés au run producteur.

**Sortie :** aucune décision ne modifie un run existant et toute relance est
reproductible et traçable.

### Correction 11 — fermer la porte de sécurité du pilote

- Qualifier stockage, scan, secrets, sauvegarde et observabilité.
- Tester restauration, incident, rétention et isolation organisationnelle.
- Obtenir les validations DSI, RSSI, DPO et juridiques requises.

**Sortie :** l’usage de données réelles reste interdit tant que toutes les
preuves de la porte ne sont pas réunies.

## 12. Règle de livraison

Chaque correction forme un lot autonome avec migration, tests ciblés,
documentation et démonstration synthétique. Les corrections 2 à 8 doivent être
livrées avant l’ouverture du raccordement moteur réel. Une correction ne doit
pas être masquée par un champ libre, une convention de nommage ou une valeur
par défaut implicite.
