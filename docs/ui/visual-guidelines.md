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
