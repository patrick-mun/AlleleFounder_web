# Charte graphique d’AlleleFounder

**Statut : décidé — 10 décembre 2026**

Cette charte décrit la direction visuelle actuellement validée pour le portail
web AlleleFounder. Elle s’applique aux écrans publics, à l’authentification et à
l’espace applicatif. Les valeurs exécutables restent centralisées dans
`src/allelefounder/static/allelefounder/css/tokens.css` : ce document explique
leur emploi et ne les remplace pas.

## Intention

L’interface doit évoquer un outil institutionnel de recherche : fiable, calme,
lisible et suffisamment distinctif pour un déploiement en CHU. Les volumes
circulaires rappellent les populations et les relations sans représenter une
structure biologique réelle ni annoncer une capacité scientifique.

- **Décidé** : conserver une palette verte, des surfaces claires et un accent
  orange réservé aux actions ou étapes qui requièrent l’attention.
- **Décidé** : distinguer visuellement le portail web du moteur scientifique
  sans illustrer ni simuler un résultat génétique.
- **Interdit** : utiliser le graphisme pour suggérer une conclusion clinique,
  un résultat scientifique ou une exécution réelle non disponible.

## Identité de marque

La piste retenue est le **noyau fondateur** : un noyau circulaire portant le
monogramme `AF`, entouré de satellites reliés et d’un point orange. Un relief
discret donne du volume au noyau, aux satellites et au monogramme.

Les ressources de production sont :

- `allelefounder-logo.svg` pour les surfaces claires ;
- `allelefounder-logo-inverse.svg` pour les surfaces vertes ;
- `allelefounder-mark.svg` pour le favicon et les usages compacts.

Le logo horizontal associe le nom `ALLELEFOUNDER` au sous-titre
« Application de génétique des populations ». Il ne doit pas être redessiné en
HTML ni remplacé par du texte lorsque l’espace permet d’utiliser le SVG.

- **Décidé** : largeur du logo applicatif fixée à `14,5 rem` sur ordinateur.
- **Décidé** : conserver une zone de respiration autour du logo et éviter tout
  étirement non proportionnel.
- **Ouvert** : définir les variantes d’impression et les tailles minimales dans
  un futur dossier de communication institutionnelle.

## Palette

| Rôle | Token principal | Usage |
|---|---|---|
| Marque | `--color-brand` | boutons principaux, navigation, états validés |
| Marque sombre | `--color-brand-dark` | survols, textes actifs, contraste |
| Marque profonde | `--color-brand-deep` | titres, liserés actifs, relief |
| Vert clair | `--color-brand-soft` | états actifs, compteurs, fonds secondaires |
| Accent | `--color-accent` | étape courante ou attention requise |
| Toile | `--color-canvas` | fond général de l’application |
| Surface | `--color-surface` | cartes, formulaires, panneaux |
| Texte | `--color-ink` | contenu principal |
| Texte secondaire | `--color-muted` | explications et métadonnées |
| Danger | `--color-danger` | échec, blocage ou erreur explicite |
| Focus | `--color-focus` | indication de focus clavier |

La couleur ne porte jamais seule une information : un état possède aussi un
libellé, une position, un numéro ou une forme. Les contrastes sont vérifiés sur
les couples réellement affichés.

## Typographie

La police de texte utilise la pile système sans sérif définie par
`--font-sans`. Les grands titres et les nombres de synthèse utilisent
`--font-display`, avec Georgia en premier choix. Cette association apporte une
présence institutionnelle sans dépendance de police externe.

- texte courant : `--text-md` avec `--line-normal` ;
- libellés secondaires : `--text-sm` ou `--text-xs` ;
- titres de section : `--text-xl` ;
- titre du tableau de bord : `--text-dashboard-title`, soit `2 rem` ;
- grands titres publics : `--text-2xl`, avec une taille fluide bornée.

Les capitales espacées sont réservées aux sourcils de section, aux petits
repères institutionnels et à la marque. Les paragraphes longs ne sont jamais
composés entièrement en capitales.

## Formes, volumes et profondeur

Les cartes utilisent des rayons modérés, un contour fin et une ombre diffuse.
Les cercles de marque peuvent employer un dégradé et une ombre interne pour
obtenir du volume. Les ombres restent décoratives : elles ne remplacent ni un
contour ni un changement d’état.

- `--radius-sm` : contrôles et étapes ;
- `--radius-md` : cartes ordinaires ;
- `--radius-lg` : panneaux principaux ;
- `--radius-round` : cercles, pastilles et statuts ;
- `--shadow-card` : cartes applicatives ;
- `--shadow-auth` : cadre d’authentification ;
- `--shadow-orb` et `--shadow-orb-light` : volumes circulaires.

## Authentification

La page de connexion juxtapose une composition circulaire de marque et un
formulaire blanc lisible. Le grand cercle partiellement visible contient la
marque et le sous-titre ; les petits cercles apportent profondeur et continuité
entre les deux zones.

L’introduction animée n’est déclenchée que depuis l’action de connexion de la
page d’accueil. Les cercles descendent, touchent visuellement le bas du cadre,
rebondissent puis la marque et le formulaire apparaissent. Un accès direct à
la route de connexion affiche immédiatement l’état final.

- **Décidé** : durée d’entrée de `2,4 s`, avec mouvement réduit respecté.
- **Décidé** : aucun CSS ou JavaScript embarqué dans le gabarit.
- **Décidé** : les écrans MFA reprennent la composition sans rejouer
  l’animation.
- **Décidé** : l’aide est représentée par un livre ouvert avec un libellé
  accessible.

## Espace applicatif

Sur ordinateur, une colonne verte fixe porte la marque, la navigation et le
contexte d’établissement. Seule la zone de travail à droite défile. Le pied de
page occupe toute la largeur sous ces deux zones.

Les entrées de navigation occupent toute la largeur de la colonne. L’état actif
associe un fond vert clair, un texte vert foncé et un liseré profond. Les
pictogrammes SVG monochromes héritent de la couleur du texte : grille pour la
vue d’ensemble, dossier pour les études, graphique pour les analyses et coche
cerclée pour les décisions.

L’aide utilise uniquement le livre ouvert. Elle est alignée sur l’axe des autres
pictogrammes mais isolée verticalement des fonctions du logiciel. Un cercle
translucide apparaît au survol et au focus clavier.

## Tableau de bord

Le tableau de bord privilégie une lecture opérationnelle : contexte et action
principale, indicateurs, avancement des études, puis activité récente.

Les huit étapes d’une étude sont présentées horizontalement. Un fond vert clair
indique une étape documentée, l’orange désigne la prochaine action et une
surface neutre signale une étape non renseignée. Le numéro et le libellé restent
toujours visibles. Le compteur décrit des étapes documentées ; il ne constitue
ni un score scientifique ni une conclusion.

## Parcours d’une étude

Les pages principales d’une étude partagent une navigation horizontale en huit
actions : contexte, cible, familles, groupes, sources, génotypes, vérification
et gel. Le même repère reste présent jusqu’aux deux dernières actions afin de
ne pas rompre le parcours lorsque l’utilisateur change de rubrique technique.
Les écrans secondaires d’édition conservent leurs liens de retour contextuels
sans répéter cette navigation complète.

Chaque page principale porte le titre compact « Préparation étape N », composé
avec l’échelle de titre applicative. La barre située dessous contient seulement
les onglets : elle ne répète ni ce titre ni un intitulé de section visible.
Son nom accessible reste fourni aux technologies d’assistance. Le premier bloc
de saisie commence directement sous la barre, reprend toute sa largeur et
utilise des angles supérieurs droits pour former une composition continue.

Les actions forment une barre continue de languettes obliques plutôt qu’une
succession de cartes. Leur silhouette exprime le passage d’une action à la
suivante sans imposer un ordre de saisie. Des séparateurs fins maintiennent le
rythme, tandis que le libellé court et le statut restent groupés sur deux
lignes, sans numérotation visuelle. Cette densité évite les ruptures de mots et
réserve le soulignement fort à l’action actuellement affichée. La barre reste
compacte afin de tenir dans la largeur du bloc de saisie sur ordinateur. Les dégradés
brillants et effets de verre sont exclus afin de conserver le ton
institutionnel.

L’action affichée et son état métier sont deux informations indépendantes.
L’action courante reçoit un contour et un focus propres. Chaque état associe un
pictogramme et un libellé persistant à sa couleur :

- **Renseigné** : des données ont été saisies sans constituer une validation ;
- **Validé** : le critère métier attendu pour l’action est satisfait ;
- **En cours** : une préparation partielle ou une action suivante est possible ;
- **Non renseigné** : aucune donnée exploitable n’est encore disponible.

Le composant peut défiler horizontalement dans sa propre zone lorsque la
largeur manque. Ce comportement local préserve les petits écrans sans décider
de la future refonte responsive globale.

### Contexte et préparation des analyses

L’étape Contexte distingue trois informations : le contexte clinique public et
sa bibliographie, les observations médicales utilisées pour décrire le modèle
de transmission, puis la préparation déclarative des analyses. Le contexte
clinique ouvre la page, car la recherche documentaire précède la définition du
plan d’étude. Le modèle de transmission reste toutefois une donnée indépendante
issue de l’observation médicale et de l’histoire familiale ; aucune divergence
avec la littérature ne produit d’avertissement ou de correction automatique.

Le bloc clinique conserve le syndrome, le gène, des termes phénotypiques et une
description destinée au rapport. Le syndrome et le gène sont présentés comme
des critères alternatifs : au moins l’un des deux doit être renseigné, sans
suggérer qu’une association entre eux est connue. La bibliographie affiche au plus cinq lignes
avant un défilement interne. Les références retenues remontent en premier et
chaque ligne associe identifiants, états textuels et lien vers le texte intégral
libre. Une nouvelle recherche remplace la liste courante ; les références d’un
syndrome ou d’un gène précédent ne sont jamais cumulées dans cette vue.
L’annexe Bibliographie de l’aperçu du rapport utilise uniquement les
références sélectionnées, vérifiées et non rétractées. L’aperçu non publié
signale avant la synthèse que son corpus se limite aux publications en accès
libre analysées et qu’une recherche complémentaire peut être nécessaire. Le
même avertissement présente l’IA comme une assistance au repérage et à la
première synthèse, sans remplacer la lecture intégrale ni l’évaluation critique
des articles par l’utilisateur. Le texte utilise des citations Vancouver
numériques selon leur première apparition ; les PMID, PMCID et DOI restent dans
l’annexe bibliographique et les liens de vérification.

La page Contexte ne montre pas les mécanismes de préparation de la synthèse.
Elle conserve seulement l’état compact de la tâche près de l’action de
génération. La couverture du corpus, le plan de rédaction et les comparaisons
transversales sont rendus sur la page Synthèse de l’étude. Lorsqu’au moins deux
publications pertinentes sont préparées, une table compare les mêmes dimensions
pour chaque article. Cette table peut défiler horizontalement ; elle ne doit pas
élargir la page ni transformer la section en une succession de cartes.

La configuration de la connexion IA reste secondaire dans cette page chargée :
un état textuel compact et un bouton ouvrent un popover natif centré. Ce panneau
porte la clé personnelle masquée, l’identifiant facultatif du projet, le test et
la suppression. La valeur enregistrée n’est jamais réaffichée ; seuls les quatre
derniers caractères servent de repère. Le panneau précise qu’un test de connexion
n’envoie aucune donnée clinique ou bibliographique.

L’assistance ponctuelle de la synthèse utilise également une interaction
contextuelle afin de conserver le passage concerné dans le champ visuel. Après
une sélection valide, une action visible « Demander à l’IA » apparaît ; le clic
droit sur cette sélection ouvre le même assistant comme raccourci facultatif.
L’action suit la fin de la sélection et reste contenue dans la zone visible.
L’assistant s’ouvre dans un panneau latéral non modal : le document reste visible
et lisible pendant la demande. Sur un écran étroit, le panneau se superpose depuis
le bord droit sans ajouter de fond bloquant. Il distingue deux intentions :
expliquer un terme ou un passage en lecture seule, ou préparer une révision du
texte. Il regroupe le passage, des consignes rapides, le prompt libre et l’attente
asynchrone. Les deux intentions se choisissent sous le prompt au moyen de deux
petits boutons exclusifs « Expliquer » et « Réviser ». Les quatre consignes
rapides forment une grille compacte de deux colonnes. La surface du formulaire
s’étend jusqu’au bas de l’espace disponible afin d’éviter une zone blanche
inexploitée, sans augmenter la hauteur de ses champs. L’action principale reste
regroupée avec les modes plutôt que d’être repoussée au bas de cette surface.
La demande, l’attente et la réponse forment un fil compact lié à la sélection ;
une question complémentaire réutilise le même passage jusqu’à ce que
l’utilisateur en sélectionne explicitement un autre. Une fois le panneau ouvert,
la fin d’une nouvelle sélection valide dans la synthèse remplace directement le
passage du fil sans demander un nouveau clic sur « Demander à l’IA ». Le prompt
et le mode choisis restent disponibles pour enchaîner les lectures. Le changement
est verrouillé pendant une génération et tant qu’une proposition de révision
attend une décision humaine. Les transitions mettent à jour uniquement ce fil :
elles ne rechargent ni le document ni sa position. Une demande conserve le
formulaire visible et désactive temporairement ses contrôles.
Le bouton principal affiche un spinner et un libellé de préparation ; aucun écran
d’attente intermédiaire ne remplace la demande. Lorsque le traitement se termine,
la réponse est ajoutée immédiatement sous le passage sélectionné, avant le prompt,
et les réponses suivantes s’y empilent jusqu’à la sélection explicite d’un autre
passage. Une explication affiche seulement le texte utile, sans carte, commentaire
ni action supplémentaire. Une révision affiche la proposition et conserve
uniquement les décisions humaines « Appliquer » ou « Écarter ». Le panneau
reprend les surfaces, la typographie, les boutons et les états de la charte. Le
fermer n’applique jamais une proposition. Sa fermeture utilise une croix compacte
avec un libellé accessible. Une réponse ne répète pas la demande que l’utilisateur
vient de saisir. Un chargement ou rechargement de la page laisse le panneau fermé,
y compris lorsqu’une tâche continue en arrière-plan ou qu’une réponse antérieure
est prête : son ouverture reste une action contextuelle explicite. Seul le fil défile. Sa hauteur ne dépasse jamais l’espace
visible de la zone de travail et s’arrête avant le footer. Sur mobile, il occupe
exactement la hauteur du viewport. Le clic droit ne remplace
pas l’action visible, afin de préserver l’usage au clavier et sur écran tactile.

- **Décidé** : l’assistant de révision ne modifie jamais directement la
  synthèse ; une application humaine explicite reste obligatoire.
- **Décidé** : l’aide à la compréhension peut définir une notion scientifique ou
  médicale en langage accessible, mais reste en lecture seule et distingue la
  définition générale de toute interprétation impossible sans contexte.
- **Interdit** : présenter une explication comme un diagnostic, un conseil
  médical, une validation scientifique ou une conclusion individuelle.
- **Décidé** : une nouvelle sélection ouvre un nouveau fil ; les réponses déjà
  produites pour le passage courant restent visibles tant que ce passage ne
  change pas.
- **Décidé** : les routes POST conservent leur redirection comme solution de
  repli sans JavaScript ; avec JavaScript, la demande, le suivi et la décision
  remplacent uniquement le fragment du fil assistant.
- **Interdit** : utiliser cette interaction pour modifier automatiquement les
  citations ou la sélection bibliographique.

Les actions documentaires affichent un état compact avec pictogramme et
libellé : en attente, en cours, terminée, échec ou contexte modifié. Le clic
enregistre le brouillon puis planifie le travail ; il ne bloque pas la page et
n’exécute aucun appel externe dans la requête HTTP.

Le panneau suivant regroupe le modèle de transmission, l’effet attendu du
variant, la pénétrance et les analyses envisagées. L’identité administrative
existante reste disponible dans un bloc séparé afin de préserver les champs et
le parcours historiques.

Les analyses sont présentées sous forme de cartes à cocher avec un pictogramme,
un intitulé et une description. L’état sélectionné associe la coche native, le
contour et le fond de marque : la couleur ne porte donc jamais seule le choix.
Le catalogue actuel couvre la parenté KING, les segments ROH, le phasage, le
déséquilibre de liaison local, le partage IBS/IBD, la structure PCA,
ADMIXTURE avec un indicateur de Shannon proposé, et l’effet fondateur.

Chaque carte indique aussi son niveau de raccordement observé dans
`Effet_fondateur2` : usage indépendant qualifié, disponibilité limitée au
pipeline effet fondateur, ou absence d’implémentation. Cette mention décrit le
contrat moteur actuel ; elle ne constitue pas un résultat scientifique.

- **Décidé** : les sélections alimentent seulement un brouillon de préparation
  versionné lié à l’étude ; elles ne publient aucune tâche scientifique.
- **Décidé** : la liste des catégories de fichiers est dérivée du catalogue
  contrôlé et ne contient ni chemin physique ni contenu génétique.
- **Décidé** : la prévisualisation peut présenter des choix non enregistrés
  sans modifier l’étude.
- **Décidé** : la validation clinique exige une description de 1 000 à 3 000
  mots et au moins une source sélectionnée, vérifiée, ouverte et non rétractée.
- **Décidé** : les identifiants, l’archive ouverte, le statut d’accès et le
  statut éditorial sont conservés avec leurs dates de contrôle.
- **Décidé** : la bibliographie complète est placée en annexe de rapport, au
  format Vancouver, avec des liens vers le texte intégral libre.
- **Décidé** : chaque utilisateur peut vérifier, remplacer ou supprimer sa
  connexion OpenAI personnelle depuis un popover du Contexte. Le test est fait
  côté serveur sur une URL fixe, et la clé est chiffrée au repos.
- **Décidé pour le prototype synthétique** : Europe PMC recherche uniquement
  des publications déclarées en accès libre avec PMID et PMCID. Un worker
  documentaire séparé du serveur web et du worker scientifique conserve le
  résumé public et un lien HTTPS vers l’archive ouverte.
- **Décidé pour le prototype synthétique** : le worker récupère le texte public
  des articles sélectionnés par l’API BioC de PMC, produit d’abord une fiche de
  preuve par article, puis transmet ces fiches structurées à la rédaction. La
  réponse est refusée si elle cite un PMCID absent, ne montre pas ses citations
  dans le texte ou sort de la plage de 1 000 à 3 000 mots ; le texte reste un
  brouillon à valider humainement.
- **Ouvert avant préproduction** : autorisation institutionnelle des flux
  Europe PMC et OpenAI, modèle autorisé, quotas, observabilité, politique de
  rafraîchissement et conditions de protection des données.
- **Interdit** : envoyer une identité de participant, un génotype, un pedigree,
  un identifiant d’échantillon ou un chemin de fichier à un service d’IA.
- **Décidé** : KING et la PCA interne sont les seuls usages indépendants
  qualifiés par les contrats actuellement observés dans le moteur.
- **Décidé** : ROH, phasage ciblé, LD local, IBS/IBD explicite et effet
  fondateur restent liés au pipeline centré sur la variation cible. Leurs cinq
  sections de données sont donc requises dans la préparation actuelle.
- **Décidé** : l’interface fusionne les besoins de toutes les analyses cochées
  avec la priorité requis, facultatif, puis non requis. Un onglet non requis est
  visible mais non activable ; un onglet facultatif reste accessible. Sans
  analyse cochée, aucun onglet n’est bloqué.
- **Ouvert** : les modes autonomes ROH, phasage, LD et IBD exigent des contrats
  moteur dédiés avant que l’interface puisse alléger leurs entrées.
- **Ouvert** : ADMIXTURE avec score de Shannon n’est pas implémenté dans le
  moteur ; ses besoins restent à qualifier avant tout raccordement.
- **Interdit** : présenter la sélection d’une carte comme un résultat, une
  validation scientifique ou le lancement effectif d’un outil.

## Accessibilité et interactions

- cibles interactives d’au moins `--target-min`, soit `2,75 rem` ;
- focus clavier visible et distinct du survol ;
- SVG décoratifs masqués aux technologies d’assistance ;
- icône seule accompagnée d’un nom accessible ;
- mouvement décoratif neutralisé avec `prefers-reduced-motion` ;
- statuts exprimés par du texte en plus de la couleur ;
- textes d’aide et paragraphes limités à une largeur de lecture confortable.

## Adaptation aux petits écrans

La direction responsive définitive reste **ouverte**. Le repli existant doit
rester fonctionnel : navigation et contenu retrouvent un défilement de page
unique, les grilles se replient et les espacements propres à l’ordinateur sont
neutralisés. Toute refonte responsive fera l’objet de propositions visuelles
avant implémentation.

## Règles d’évolution

- réutiliser les tokens et composants existants avant d’en créer de nouveaux ;
- ajouter une valeur visuelle partagée dans `tokens.css`, jamais en dur dans un
  composant ;
- préserver les routes, formulaires, autorisations et contrats métier ;
- ne pas ajouter de dépendance front-end pour un pictogramme ou un effet
  réalisable en SVG ou en CSS ;
- conserver un ton institutionnel et des exemples exclusivement synthétiques ;
- soumettre toute nouvelle famille de composants ou toute modification de
  palette à une validation visuelle avant généralisation.
