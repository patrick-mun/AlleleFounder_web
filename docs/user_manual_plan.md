# Plan de réalisation du manuel utilisateur intégré

## Objectif

Publier l’aide dans AlleleFounder afin qu’elle soit accessible aux utilisateurs
sans consulter le dépôt de code. Le manuel évolue avec chaque lot fonctionnel et
utilise exclusivement des exemples et captures synthétiques.

## Suivi

| Étape | Contenu | État |
|---|---|---|
| 1 | Centre d’aide public et authentifié, navigation et règles d’accès | Terminé |
| 2 | Demande d’accès, activation, MFA, connexion et récupération | Terminé |
| 3 | Aides contextuelles des étapes Contexte à Génotypes | Terminé |
| 4 | Captures explicatives issues d’un jeu de démonstration stable | Terminé |
| 5 | Relecture, accessibilité, liens, rôles et procédure de maintenance | Terminé |

## Décidé

- le Centre d’aide public est accessible sans compte depuis `/aide/` ;
- l’aide relative au travail dans une organisation est accessible depuis
  `/app/aide/` avec les mêmes contrôles d’accès que l’application ;
- chaque écran métier porte à terme un lien « Aide sur cette étape » vers une
  ancre stable ;
- la synthèse d’une étude donne accès au Centre d’aide avant l’ouverture d’une
  étape ;
- une aide contextuelle ne présente que l’étape demandée, sans navigation vers
  les autres étapes, et permet de revenir directement à l’écran d’origine ;
- les pages sont rendues par Django, versionnées avec l’application et ne
  dépendent d’aucun service public externe ;
- les captures utilisent uniquement l’organisation et les données de
  démonstration synthétiques ;
- chaque image possède un texte alternatif et une légende explicative.
- la première version utilise une capture réelle par étape et des explications
  textuelles sous l’image ; les repères graphiques ne sont ajoutés que lorsque
  l’image seule ne permet pas d’identifier la zone décrite.

## Proposé

- une page par parcours public et par étape de préparation d’une étude ;
- une recherche dans l’aide seulement lorsque le volume d’articles le justifie.

## Ouvert

- besoin futur de repères numérotés pour les écrans plus complexes ;
- nécessité de captures mobiles pour le premier pilote ;
- mécanisme futur de retour utilisateur sur un article.

## Interdit

- capture contenant une identité, une adresse professionnelle ou une donnée
  génétique réelle ;
- copie d’un secret, d’un code MFA, d’un jeton ou d’un chemin de stockage ;
- documentation d’un comportement non implémenté comme s’il était disponible ;
- aide hébergée exclusivement sur une plateforme externe.

## Critère de fin par étape

Une étape est terminée lorsque ses pages sont reliées depuis l’interface, que
les liens et contrôles d’accès sont testés, que les limites actuelles sont
explicites et que les contrôles HTML du projet réussissent.
