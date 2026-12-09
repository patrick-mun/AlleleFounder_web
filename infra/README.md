# Infrastructure du lot 1

Le fichier `compose/compose.yaml` fournit PostgreSQL 18.7, l’application web et
un worker applicatif séparé pour le développement et les tests d’intégration.
Les images de base sont
épinglées par digest. Ce compose n’est pas une définition de production CHU.
La construction collecte les fichiers statiques versionnés ; WhiteNoise les
sert ensuite depuis le processus Gunicorn.

## Démarrage local

```bash
cp .env.example .env
docker compose --env-file .env -f infra/compose/compose.yaml up -d db
set -a && source .env && set +a
export POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=55432
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver
```

## Exécution complète dans Docker

```bash
docker compose --env-file .env -f infra/compose/compose.yaml up -d db
docker compose --env-file .env -f infra/compose/compose.yaml build web
docker compose --env-file .env -f infra/compose/compose.yaml \
  run --rm web python manage.py migrate --noinput
docker compose --env-file .env -f infra/compose/compose.yaml up -d web worker
```

L’application est ensuite accessible sur `http://localhost:8000` et PostgreSQL
sur `127.0.0.1:55432` depuis le poste. Entre conteneurs, PostgreSQL reste sur
`db:5432`.

Le service `worker` consomme la file transactionnelle du lot 6 avec la commande
`process_analysis_tasks`. Il utilise uniquement l'adaptateur simulé et monte le
stockage des instantanés en lecture seule. Il ne contient ni le moteur
Effet_fondateur2, ni PLINK, KING, bcftools, SHAPEIT5 ou Java. Pour traiter une
tâche unique lors d'un diagnostic local :

```bash
docker compose --env-file .env -f infra/compose/compose.yaml \
  run --rm worker python manage.py process_analysis_tasks --once
```

## Sources ACPA synthétiques

Le volume Docker `evidence_data` représente le stockage géré du prototype.
L’utilisateur choisit la source depuis son ordinateur dans la fiche de
l’individu ; le navigateur transmet le fichier et l’adaptateur le conserve sous
une clé générée qui ne contient ni le chemin client ni le nom d’origine.
PostgreSQL contient seulement les métadonnées, la taille et l’empreinte.

Ce volume illustre le contrat de stockage, pas le choix de production. Le même
port devra être raccordé au stockage retenu par la DSI (disque géré, NAS/NFS ou
stockage objet interne), avec chiffrement, scan antimalware, quotas, sauvegarde
et rétention. Le mode `simulated-clean` du compose est réservé aux données
synthétiques et interdit pour des données réelles.

Ne jamais réutiliser les valeurs d’exemple hors d’un poste de développement.
Les opérations de migration et de retour arrière sont décrites dans
`docs/runbooks/`.
