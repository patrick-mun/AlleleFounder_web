# AlleleFounder Web

Interface web Django du logiciel AlleleFounder.

Ce dépôt accueillera le plan de contrôle de l’application : comptes,
organisations, études familiales, autorisations, orchestration des analyses et
historique. Les calculs scientifiques restent dans le moteur autonome
[Effet_fondateur2](https://github.com/patrick-mun/Effet_fondateur2).

## Statut

Les lots 1 et 2 fournissent le socle Django et le premier parcours produit :
PostgreSQL obligatoire, demande publique examinée par un administrateur,
invitation privée, inscription par le demandeur, adresse vérifiée et MFA
obligatoire. Le demandeur choisit une passkey ou un mot de passe complété par
une application de codes. Les organisations restent isolées avec quatre rôles.

Le lot 3 introduit les brouillons d’étude, la cible autosomale, les familles et
les individus. Le lot 4 permet de sélectionner les sources synthétiques depuis
le poste utilisateur et de les copier vers un stockage géré. La correction 3
ajoute le dépôt multiple et le rapprochement versionné avec les échantillons :
une proposition n’est utilisable qu’après confirmation humaine. Les preuves
versionnées du génotype cible restent compatibles avec les liens historiques.
Les Administrateurs et Analystes modifient ces objets ; les
Relecteurs et Lecteurs les consultent. Les révisions concurrentes sont refusées
sans écrasement silencieux. Aucun calcul scientifique n’est exécuté par Django.

Le lot 0 de conception est documenté dans [`docs/`](docs/README.md) :

- architecture, frontières et découpage des applications ;
- modèle métier initial et invariants multi-organisation ;
- contrats d’intégration progressifs avec le moteur ;
- plan de développement en lots avec tests et critères de sortie.

L’audit fonctionnel précédant le raccordement réel du moteur est consolidé
dans le [plan correctif](docs/audit_corrections_plan.md). Il définit notamment
les échantillons, le rapprochement des fichiers ACPA, les témoins locaux, les
panels externes, les profils d’analyse et le plan résolu à approuver.

Les corrections 1 à 8 sont implémentées dans l’arbre de travail : échantillons
biologiques, références externes, rapprochements confirmés et groupes
analytiques versionnés avec import synthétique de témoins locaux. Les sources
confirmées suivent désormais une qualification ACPA explicite avant d’entrer
dans un nouveau snapshot. Le catalogue expose aussi les profils d’analyse
publiés, les releases moteur qualifiées et les références externes compatibles
résolues par clés logiques et empreintes. Tout nouveau run part d’un plan séparé
du snapshot et approuvé par un autre relecteur sur quatre empreintes exactes,
sans appeler le moteur réel.

La cible initiale de déploiement est une installation institutionnelle sur
l’infrastructure interne du CHU. L’architecture devra rester portable vers une
éventuelle offre SaaS ultérieure.

## Principes initiaux

- ne pas recopier la logique scientifique du moteur dans Django ;
- raccorder le moteur par des contrats et versions explicites ;
- utiliser uniquement des données synthétiques pendant la construction ;
- séparer les requêtes web des traitements scientifiques asynchrones ;
- ne jamais versionner de donnée génétique, de secret ou de résultat de run.

## Développement

Python 3.12 est requis. PostgreSQL reste obligatoire en local et en test : il
n’existe aucun repli SQLite. Node.js 22 LTS, épinglé dans `.nvmrc`, sert
uniquement aux contrôles HTML/CSS/JavaScript.

```bash
cp .env.example .env
python3.12 -m venv .venv
.venv/bin/pip install --require-hashes -r requirements/development.txt
.venv/bin/pip install --no-deps -e .
npm ci
docker compose --env-file .env -f infra/compose/compose.yaml up -d db
set -a && source .env && set +a
export POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=55432
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver
```

Les contrôles ordinaires sont :

```bash
.venv/bin/ruff format --check .
.venv/bin/ruff check .
DJANGO_SETTINGS_MODULE=allelefounder.config.settings.test \
  .venv/bin/python manage.py test
.venv/bin/python manage.py check
.venv/bin/python manage.py makemigrations --check --dry-run
npm run lint:web
```

## Créer un compte et se connecter en local

L’inscription libre reste fermée. Un utilisateur commence par demander un
accès, puis un administrateur accepte ou refuse cette demande. Le compte est
créé seulement lorsque le demandeur ouvre son lien personnel et termine son
inscription.

### Préparer le premier administrateur

Après le démarrage de PostgreSQL et l’application des migrations, créer le
premier compte d’administration :

```bash
.venv/bin/python manage.py createsuperuser
```

Avec l’application exécutée dans Docker, utiliser à la place :

```bash
docker compose --env-file .env -f infra/compose/compose.yaml \
  exec web python manage.py createsuperuser
```

Ce superutilisateur administre la plateforme depuis
`http://localhost:8000/administration/`. Il reste volontairement extérieur aux
organisations et ne reçoit aucun accès implicite à leurs espaces métier.

Pour passer du superutilisateur à un compte d’organisation, cliquer sur
**Changer de compte**, puis se reconnecter depuis
`http://localhost:8000/account/login/`. La page de connexion est commune : un
administrateur de plateforme est dirigé vers `/administration/`, tandis qu’un
utilisateur membre d’une organisation est dirigé vers `/app/`.

Le compose local active également une simulation développeur. Depuis
`/administration/`, le superutilisateur peut choisir une organisation
synthétique et un rôle afin d’afficher et tester `/app/` sans créer d’adhésion.
Un bandeau signale ce contexte. Le compose autorise explicitement les écritures
sur les données locales de démonstration ; le réglage de base les bloque. Cette
fonction est désactivée par défaut hors du réglage local et n’est jamais activée
par les réglages de production.

Le compose local crée un volume `evidence_data` réservé aux sources. Depuis la
fiche de l’individu ou le dépôt multiple, l’utilisateur choisit un ou plusieurs
fichiers `.txt`, `.tsv` ou `.csv` sur son ordinateur. Le navigateur les transmet
par flux et Django les stocke sous des clés opaques, calcule leurs empreintes
SHA-256 et ne conserve que leurs métadonnées dans PostgreSQL. La table de
rapprochement exige ensuite une confirmation humaine. Il n’existe pas de limite applicative arbitraire
de 10 Mio ; les quotas et limites de l’infrastructure de production restent à
fixer avec la DSI. Après confirmation, l’analyste déclenche une qualification
qui relit taille et empreinte, vérifie le contrôle de sécurité, reconnaît
l’encodage et la structure ChAS ACPA, puis lie une matérialisation déterministe
à l’empreinte originale. Cette qualification structurelle ne remplace pas les
contrôles scientifiques du moteur.

### Demander et activer un compte utilisateur

1. Sur la page d’accueil `http://localhost:8000/`, cliquer sur
   **Demander un accès**.
2. Saisir l’adresse professionnelle, l’établissement et la justification, puis
   envoyer la demande. Aucune donnée génétique ou clinique ne doit être saisie.
3. L’administrateur se connecte depuis `http://localhost:8000/account/login/`,
   puis ouvre `http://localhost:8000/administration/demandes-acces/`.
4. Pour la demande concernée, l’administrateur sélectionne une organisation
   existante ou indique le nom d’une nouvelle organisation, choisit le rôle et
   clique sur **Accepter et envoyer le lien**.
5. En développement local, ouvrir Mailpit sur `http://localhost:8025/`,
   sélectionner l’e-mail d’invitation, puis ouvrir le lien personnel. En
   production, cet e-mail arrive dans la boîte du demandeur.
6. Sur la page **Finaliser mon inscription**, renseigner le prénom et le nom,
   puis choisir une méthode de connexion :
   - **Clé d’accès — recommandée** : enregistrer ensuite la clé d’accès proposée
     par le navigateur ou le système ;
   - **Mot de passe et application de codes** : définir le mot de passe, puis
     scanner le QR code avec une application TOTP et saisir le code généré.
7. Une fois la méthode de sécurité configurée, ouvrir **Mon espace** ou
   `http://localhost:8000/app/`. La page **Vue d’ensemble** du compte affiche
   l’organisation active et le rôle attribué.

Le lien personnel valide l’adresse de courriel et ne doit pas être partagé.
L’administrateur choisit l’organisation et le rôle, mais le demandeur renseigne
lui-même son identité et sa méthode de connexion.

### Se connecter après l’activation

1. Ouvrir `http://localhost:8000/` et cliquer sur **Connexion**, ou aller
   directement sur `http://localhost:8000/account/login/`.
2. Utiliser la méthode choisie pendant l’activation :
   - avec une clé d’accès, cliquer sur **Se connecter avec une clé d’accès** et
     confirmer la demande du navigateur ou du système ;
   - avec un mot de passe, saisir l’adresse professionnelle et le mot de passe,
     puis fournir le code temporaire de l’application TOTP.
3. Après authentification, l’application ouvre `http://localhost:8000/app/`.
   Si le compte appartient à plusieurs organisations, sélectionner d’abord
   l’organisation à utiliser.

Si la connexion réussit mais que la page du compte n’est pas accessible,
vérifier que l’adresse est validée, que la double vérification est configurée
et qu’une adhésion active à une organisation a bien été attribuée.

En production, `DJANGO_MFA_ENCRYPTION_KEY` et
`DJANGO_AI_CREDENTIAL_ENCRYPTION_KEY` doivent être deux clés distinctes de
`DJANGO_SECRET_KEY`. La seconde chiffre les clés OpenAI personnelles au repos ;
sa rotation nécessite une procédure de rechiffrement avant remplacement. Le
serveur SMTP, les hôtes autorisés, l’origine CSRF et les identifiants PostgreSQL
sont également obligatoires. `ALLELEFOUNDER_NCBI_EMAIL` identifie auprès des
E-utilities NCBI le contact technique institutionnel du connecteur PubMed ; il
est obligatoire en production.

Pour exécuter l’ensemble dans Docker :

```bash
docker compose --env-file .env -f infra/compose/compose.yaml up -d db mailpit
docker compose --env-file .env -f infra/compose/compose.yaml build web
docker compose --env-file .env -f infra/compose/compose.yaml \
  run --rm web python manage.py migrate --noinput
docker compose --env-file .env -f infra/compose/compose.yaml \
  up -d web worker assistant-worker mailpit
```

`assistant-worker` traite uniquement les recherches bibliographiques publiques
Europe PMC et PubMed, ainsi que les brouillons documentaires planifiés. Il est
séparé du serveur web et du worker scientifique ; aucun outil du moteur n’y est
lancé.

Les règles de contribution et contrôles de sécurité sont définis dans
[`AGENTS.md`](AGENTS.md). Les procédures d’exploitation minimales sont sous
[`docs/runbooks/`](docs/runbooks/).
