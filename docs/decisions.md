# Audit de conception et registre des décisions

**Date de l’audit :** 27 novembre 2026

## 1. Documents audités

L’audit initial a couvert `AGENTS.md`, `README.md`, `SESSION.md`, le dossier
d’architecture HTML, le contrat d’infrastructure, la checklist de sécurité et
les contrats V2 relatifs à l’orchestrateur, aux métadonnées, aux sources ACPA,
à la conversion, au variant cible, au gel des cohortes et au rapport. Les
schémas `samples_master`, `target_variant_metadata`,
`target_variant_genotypes` et `run_manifest`, ainsi que la CLI publique, ont
été vérifiés pour distinguer les intentions des interfaces réellement exposées.

## 2. Résultat de l’audit

Les documents convergent sur les points structurants : famille d’abord,
génotype explicite, provenance, instantanés immuables, décisions liées aux
empreintes, séparation web/worker, stockage hors base et prudence scientifique.
Ils suffisent pour concevoir le socle sans choisir aujourd’hui l’infrastructure
finale du CHU.

Les écarts à ne pas masquer sont :

- les maquettes décrivent parfois des capacités futures comme un parcours
  continu, alors que l’annulation, le verrou de reprise et plusieurs étapes de
  production ne sont pas encore contractés par le moteur ;
- la CLI publique valide la configuration et `samples.master.tsv`, mais ne
  fournit pas encore de commande autonome observée pour valider le couple cible
  et génotypes ;
- l’architecture historique regroupe plusieurs responsabilités dans `studies`
  et `analyses`; le découpage proposé ici isole preuves, instantanés et
  intégration pour limiter leur couplage ;
- les états produit, file de tâches, manifest V2 et interprétation scientifique
  sont différents et doivent rester stockés séparément ;
- l’approbation du registre est actuellement encodée dans la configuration
  avant un nouveau run, tandis que certaines décisions suivantes portent sur
  des artefacts de run. Le modèle web doit accepter ces deux portées.

## 3. Décidé

- Python 3.12.16, Django 5.2.19 LTS et dépendances résolues avec `pip-tools` ;
- PostgreSQL 18.7 pour l’environnement conteneurisé du lot 1 ;
- configuration par variables d’environnement validées strictement, sans repli
  SQLite ;
- WhiteNoise 6.12.0 pour servir les fichiers statiques collectés dans l’image
  applicative Gunicorn ;
- Django modulaire, PostgreSQL, rendu serveur et Python 3.12.
- Utilisateur personnalisé avant la première migration.
- Schéma partagé avec `Organization` comme frontière obligatoire et testée.
- Installation mono-CHU initiale, architecture portable sans cloud public
  obligatoire.
- Un fichier source génétique principal par échantillon pour le contrat ACPA
  courant ; le modèle actuel par individu sera migré sans réécrire les
  snapshots historiques.
- Une preuve explicite et sourcée du génotype cible par individu au gel.
- Instantanés, runs, décisions et artefacts immuables par version.
- Worker séparé pour le moteur et les outils scientifiques.
- Images applicative et scientifique distinctes lors du raccordement réel.
- Données synthétiques uniquement jusqu’à clôture de la porte de sécurité.
- Livraison progressive des pages à partir du lot 2, selon la carte décrite dans
  `ui_delivery_plan.md` ; le socle technique du lot 1 n'est pas l'interface
  produit.
- Le parcours actuel en sept repères reste l’état livré. Le parcours cible
  sépare onze responsabilités : Contexte, Cible, Familles/individus/
  échantillons, Groupes analytiques, Sources ACPA, Génotypes, Vérification,
  Profil, Références externes, Approbations, puis Gel et lancement.
- `django-allauth[mfa]` 65.23.0 pour l'adresse vérifiée, TOTP, codes de
  récupération, passkeys et sessions ; les secrets MFA sont chiffrés au repos
  par un adaptateur AlleleFounder avec une clé de production distincte, et
  l'inscription publique reste fermée.
- demande d'accès publique sans création de compte, décision par un
  administrateur de plateforme, puis inscription par lien personnel ; le lien
  valide l'adresse et le demandeur renseigne lui-même son identité avant de
  choisir passkey ou mot de passe avec TOTP.
- administration globale séparée des organisations : un superutilisateur
  supervise la plateforme sans adhésion métier ni accès implicite aux données
  d'un établissement.
- simulation développeur explicite, limitée au réglage local et sans
  `Membership` persistée ; les écritures restent bloquées par défaut et ne sont
  permises que par un second réglage explicite du compose local. Elle ne
  constitue jamais une autorisation de production.
- application `studies` séparant modèles, formulaires, sélecteurs tenantés,
  services transactionnels et vues ; Administrateur et Analyste modifient les
  brouillons, Relecteur et Lecteur les consultent.
- révision optimiste explicite sur `Study` et historique ciblé
  `StudyRevisionEvent` ; toute écriture verrouille l’étude et refuse une
  révision obsolète sans écrasement.
- application `evidence` séparant stockage géré, références,
  services transactionnels, sélecteurs tenantés et vues ; PostgreSQL ne conserve
  que les métadonnées, l'empreinte et une clé relative opaque résolue côté serveur.
- sélection native depuis le poste utilisateur puis copie segmentée vers un
  backend géré et partitionné par organisation ; le chemin absolu du poste
  client n'est jamais transmis ni conservé.
- `SampleSourceAssignment` sépare désormais individu, échantillon, fichier et
  affectation versionnée. Le téléversement depuis une fiche et le
  téléversement groupé alimentent le même service de rapprochement ;
  `IndividualSource` reste un pont de compatibilité créé uniquement après
  confirmation humaine.
- Le nom du fichier peut produire une proposition de rapprochement avec une
  référence de laboratoire, mais jamais une association silencieuse.
- La qualification ACPA est déclenchée seulement après confirmation humaine.
  Elle relit l’intégrité, reconnaît le contrat ChAS et conserve des diagnostics
  sans valeur génétique. Une extension seule n’est jamais une preuve de format.
- Un nouveau snapshot consomme les affectations échantillon–source confirmées
  et acceptées. Sa copie canonique est un artefact privé réservé au worker ; le
  manifest relie empreintes originale et matérialisée. `IndividualSource` et
  les snapshots antérieurs restent lisibles sans réécriture.
- Les témoins locaux sont des échantillons de l’étude dans un groupe analytique
  explicite ; les panels 1000 Genomes ou équivalents sont des références
  externes versionnées et ne sont pas des témoins de l’étude.
- Les versions approuvées d’un groupe analytique sont immuables. Une nouvelle
  version reprend explicitement leur composition et ne remplace la précédente
  qu’après approbation humaine. `control_group_labels` provient uniquement des
  groupes témoins approuvés, jamais du statut clinique ou du génotype.
- Un run réel référence un plan résolu immuable combinant snapshot, profil
  publié, références approuvées et release moteur qualifiée.
- Les profils d’analyse et releases moteur sont des contrats globaux publiés
  par l’administration de plateforme. Leur compatibilité porte sur une version
  exacte et un assemblage ; leur retrait n’altère aucun usage historique.
- Une option analyste n’est acceptée que si son chemin sous les paramètres
  d’une étape, son type et ses bornes figurent dans la liste blanche empreintée
  du profil. Les commandes, outils et politiques de sécurité restent interdits.
- remplacement d'une source par désactivation datée du lien précédent et
  filiation explicite vers celui-ci ; l'ancienne version reste traçable selon
  la politique de rétention.
- preuve de génotype cible explicitement liée à une source active, versionnée et
  limitée aux allèles REF/ALT déclarés ; aucune donnée clinique ou familiale ne
  participe à sa détermination.
- pour le lot 6 synthétique, file transactionnelle PostgreSQL consommée par un
  processus worker séparé ; la création du run et du message est atomique, un
  bail expiré permet la reprise après perte du worker et la livraison reste
  idempotente ;
- états de run simulés `QUEUED`, `RUNNING`, `SUCCEEDED`, `FAILED` et `BLOCKED`,
  avec conservation des tentatives et distinction explicite de
  `NOT_EVALUATED` au niveau des étapes ;
- aucune annulation n'est exposée tant qu'un protocole sûr n'est pas défini.
- les références scientifiques externes sont globales, versionnées et
  immuables après qualification ; leur publication exige une compatibilité
  exacte profil–release–assemblage, et leur résolution ne transporte que des
  clés logiques et des empreintes, jamais un chemin ou une URL analyste ;
- tout nouveau run exige un plan résolu approuvé ; quatre décisions immuables
  portent sur le registre, les affectations, les groupes et le plan complet,
  avec séparation obligatoire entre l’auteur du plan et son relecteur ; les
  runs historiques gardent un plan nul et ne sont jamais migrés artificiellement ;
- le contexte clinique destiné au rapport est versionné séparément du modèle de
  transmission observé et des preuves de génotype ; la littérature ne valide,
  ne corrige et ne présélectionne jamais ces données ;
- une référence bibliographique de rapport est distincte d’un
  `ReferenceAssetVersion` utilisé comme entrée scientifique. Elle conserve PMID,
  PMCID, DOI, archive ouverte, contrôles d’identité, accès et statut éditorial ;
- seule une référence sélectionnée, vérifiée, accessible en texte intégral et
  non rétractée peut apparaître dans l’annexe Bibliographie. La validation du
  texte clinique reste humaine et attribuée. Une référence jugée non pertinente
  peut être écartée sans suppression physique : elle est désélectionnée, exclue
  du rapport et des générations, reste auditée et peut être restaurée ;
- la connexion OpenAI est personnelle au compte utilisateur. Sa clé est reçue
  uniquement par le serveur, chiffrée avec une clé d’application dédiée, jamais
  réaffichée et supprimable par son propriétaire. Le test vise un point d’accès
  OpenAI fixe, ne transmet aucune donnée d’étude et conserve seulement un état,
  un repère de quatre caractères et une trace d’audit sans secret ;
- les recherches Europe PMC et PubMed, ainsi que les générations OpenAI du
  prototype, utilisent une file PostgreSQL avec bail, consommée par un worker
  documentaire distinct du serveur web et du worker scientifique. La requête
  HTTP ne fait que conserver le brouillon et l’intention ;
- Europe PMC et PubMed sont interrogés en parallèle à partir des critères
  cliniques disponibles : libellé public distinctif du syndrome ou de la
  maladie, symbole du gène, ou les deux. Au moins un de ces deux champs est
  requis ; l’absence de l’autre est conservée et ne produit aucune association
  gène-maladie déduite. Les qualificatifs génériques et
  numéros de sous-type ne sont pas exigés dans chaque notice. Les notices
  doivent posséder un résumé, un PMID, un PMCID et un accès intégral libre ; la
  pertinence est contrôlée localement sur les critères renseignés, avec une
  tolérance aux variations orthographiques mineures du syndrome. Les doublons
  sont fusionnés tout en
  conservant chaque catalogue de découverte et l’URL de l’archive PMC. La
  préparation documentaire récupère ensuite le texte intégral public des seuls
  articles sélectionnés par l’API officielle BioC de PMC. Le contenu normalisé
  est empreinté, daté et distingué explicitement d’un résumé seul ;
- chaque recherche réussie remplace le corpus bibliographique courant au lieu
  de cumuler ses résultats avec la recherche précédente. Un changement de
  syndrome ou de gène archive immédiatement le corpus actif et sa sélection ;
  les références antérieures restent conservées pour l’audit mais sont exclues
  de la page, du rapport et des générations suivantes ;
- avant toute rédaction, chaque publication produit une fiche de preuve
  structurée : rôle dans le corpus, niveau de lecture, type d’étude, population,
  phénotypes, génétique et transmission, méthodes, résultats, mécanismes,
  limites et repères dans l’article. Au moins un texte intégral doit être
  analysable pour autoriser une synthèse ;
- la rédaction OpenAI reçoit les fiches de preuve comparables et suit un plan
  thématique contrôlé, jamais un empilement de résumés d’articles. Une matrice
  comparative est conservée lorsque le corpus contient au moins deux
  publications pertinentes ;
- les sorties OpenAI suivent des schémas JSON stricts. Toute affirmation ou
  citation liée à un PMCID extérieur au corpus préparé est rejetée. Les PMCID
  restent des identifiants de contrôle internes : le serveur les convertit en
  citations Vancouver numériques selon leur première apparition et conserve
  cet ordre pour l’annexe bibliographique. La synthèse doit contenir de 1 000 à
  3 000 mots et reste au statut de brouillon jusqu’à une validation humaine
  explicite ;

## 4. Proposé

- paquet source sous `src/allelefounder/` ;
- applications Django séparées `evidence`, `snapshots`, `analyses`,
  `artifacts`, `audit` et `integration` ; l’application `studies` est désormais
  décidée et implémentée ;
- nouvel instantané immuable à chaque gel, à confirmer au lot 5 sur la base de
  la révision courante déjà implémentée ;
- compilation déterministe dans des services purs, puis validation autoritative
  via l’adaptateur de la version épinglée du moteur ;
- invitation privée, adresse vérifiée et MFA pour le premier pilote ;
- identifiants internes opaques dans les tâches et les URLs ;
- adaptateur du moteur réel à partir du lot 7, après publication d'une version
  et d'un digest scientifique qualifiés ;
- maquettes d'architecture utilisées comme référence de parcours et de
  hiérarchie visuelle ; textes publics, logo et domaine restent à valider.

## 5. Décisions réellement bloquantes

### Décisions clôturées lors de l’initialisation du lot 1

| Décision | Proposition | Pourquoi elle bloque |
|---|---|---|
| Version Django et résolution des dépendances | Django 5.2.19 LTS et `pip-tools` 7.7.0, fichiers verrouillés avec empreintes | détermine le squelette, les réglages et la politique de maintenance |
| Nom du paquet Python et modèle utilisateur | `allelefounder`, utilisateur personnalisé par courriel | très coûteux à changer après les premières migrations |
| Convention de configuration | variables/fichiers injectés, validation stricte au démarrage | conditionne tous les environnements et tests |

Le nom de paquet et le modèle utilisateur sont retenus dans cette conception.
Ces trois décisions sont désormais implémentées. Le modèle utilisateur est créé
par la migration initiale `accounts.0001_initial` avant toute migration métier.

### Avant les lots ultérieurs

| Échéance | Décision bloquante |
|---|---|
| Lot 2 | stratégie d’intégration future au SSO CHU ; la bibliothèque MFA/invitation est désormais décidée |
| Lot 4 | le backend local, les formats synthétiques et l'absence de plafond applicatif arbitraire sont décidés ; les quotas d'infrastructure, le backend institutionnel, son chiffrement et la rétention restent bloquants avant préproduction |
| Lot 5 | entrée publique supportée pour valider toutes les entrées V2 compilées |
| Lot 6 | clôturé pour le prototype : file PostgreSQL, livraison avec bail, verrouillage et reprise idempotente ; le broker institutionnel reste à choisir avant préproduction |
| Lot 7 | digest de l’image scientifique, manifeste de build et limites de ressources |
| Préproduction | PostgreSQL, coffre de secrets, TLS, courrier et observabilité institutionnels |
| Données réelles | RPO/RTO, conservation, suppression, responsabilités et validations de sécurité/juridiques |

## 6. Ouvert mais non bloquant aujourd’hui

- nom public et identité visuelle définitive ;
- import familial en masse et téléversement reprenable des très grands ACPA ;
- SSO institutionnel exact ;
- plateforme de conteneurs ou machines virtuelles du CHU ;
- quotas commerciaux, facturation et inscription publique ;
- API publique ;
- fournisseur bibliographique institutionnel final, politique de
  rafraîchissement, modèle OpenAI autorisé, quotas et autorisation des flux par
  la sécurité et la protection des données. Le raccordement actuel est limité
  au prototype sur données synthétiques et ne vaut pas autorisation de
  préproduction ;
- suppression définitive et durée de conservation ;
- annulation d’un run scientifique.
- broker institutionnel final : la file PostgreSQL décidée au lot 6 est le
  backend autonome du prototype, pas une décision d'exploitation CHU.

Le backend de stockage institutionnel (objet ou équivalent interne), le
chiffrement au repos, le scan antimalware réel et la politique de rétention sont
**ouverts**. Le stockage local du lot 4 est **interdit** pour des données réelles
et ne vaut pas décision de production.

## 7. Interdit par l’architecture

- modifier ou copier une méthode scientifique dans Django ;
- déduire un génotype depuis une caractéristique clinique ou familiale ;
- exécuter le pipeline dans le processus web ;
- considérer une fonction privée du moteur comme contrat public ;
- conserver des blobs génétiques dans PostgreSQL ;
- rendre un chemin physique ou une URL signée durable visible dans l’audit ;
- réécrire un instantané, un run, une décision ou un artefact publié ;
- présenter `READY_FOR_SCIENTIFIC_REVIEW` comme preuve d’effet fondateur ;
- utiliser un modèle d’IA comme source bibliographique, inventer une citation
  ou lui transmettre une donnée clinique individuelle, génétique ou
  directement identifiante ;
- utiliser des données réelles avant clôture documentée des portes de sécurité.

## 8. Recommandation de passage au lot 1

Faire relire et accepter ce lot 0, puis ouvrir un lot 1 limité à la sélection
documentée des versions, au squelette Django, au modèle utilisateur vide, à
PostgreSQL et aux contrôles de santé. Ne pas commencer simultanément
l’authentification complète, les études ou le raccordement du moteur.

## 9. Audit fonctionnel du 9 décembre 2026

Le [plan correctif](audit_corrections_plan.md) complète cet audit historique.
Il est désormais la référence pour l’ordre des corrections à effectuer avant
le lot 7 réel. En cas de divergence avec une description historique des lots 3
à 6, l’état déjà livré reste vrai, mais la cible et les prérequis sont ceux du
plan correctif.
