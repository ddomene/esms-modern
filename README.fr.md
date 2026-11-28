# ⚽ ESMS Modern – Simulateur Tactique et Portail de Compétitions de Football

[![Español](docs/badges/lang-es.svg)](README.md)
[![English](docs/badges/lang-en.svg)](README.en.md)
[![Français](docs/badges/lang-fr.svg)](README.fr.md)

[![Release](https://img.shields.io/github/v/release/ddomene/esms-modern?color=10b981&label=Release&style=flat-square)](https://github.com/ddomene/esms-modern/releases/latest)
![CI](https://github.com/ddomene/esms-modern/actions/workflows/ci.yml/badge.svg?branch=master)
![Licence](https://img.shields.io/badge/Licence-MIT-blue?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white&style=flat-square)
![FastAPI](https://img.shields.io/badge/FastAPI-Async-009688?logo=fastapi&logoColor=white&style=flat-square)
![React](https://img.shields.io/badge/React%20%2B%20TypeScript-Vite-61DAFB?logo=react&logoColor=0b1320&style=flat-square)
![Base de données](https://img.shields.io/badge/BDD-SQLite%20%7C%20PostgreSQL%2016-336791?logo=postgresql&logoColor=white&style=flat-square)
![Intégrité](https://img.shields.io/badge/Antifraude-HMAC--SHA256-f59e0b?style=flat-square)

**ESMS Modern** est une plateforme complète de simulation tactique de football et de gestion de compétitions (championnats, coupes, phases de groupes et playoffs). Elle combine un **moteur déterministe en Python**, une **API REST/WebSocket avec FastAPI** et un **portail web moderne en React + TypeScript**, tout en conservant une compatibilité bidirectionnelle avec les fichiers `.txt` et `*sht.txt` d'ESMS classique.

![Portail Officiel de Compétitions ESMS Modern](docs/screenshots/02-competition-hub.png)

---

## 🗺️ Feuille de Route (Prochaines Versions)

Voici la feuille de route prévue pour l'évolution d'**ESMS Modern** après la première version stable (`v1.0`) :

| Version | Axe Principal | Statut |
| :--- | :--- | :--- |
| **v1.0** | Moteur dual (12/6 postes), Portail Web Broadcast, Chronique Éditoriale, Sceau SHA-256, Transfermarkt et Suite Admin | ![Publié](https://img.shields.io/badge/Publi%C3%A9-10b981?style=flat-square) |
| **v1.1** | Marché des transferts, budgets de clubs et webhooks automatiques vers Discord / Telegram | ![Prochaine Version](https://img.shields.io/badge/Prochaine%20Version-0ea5e9?style=flat-square) |
| **v1.2** | Archives multi-saisons, palmarès, records et cartes graphiques PNG pour forums | ![Planifié](https://img.shields.io/badge/Planifi%C3%A9-f59e0b?style=flat-square) |
| **v1.3** | Visualiseur tactique 2D dans le Match Center, carte de tirs `xG` et multiplex de journée en direct | ![Planifié](https://img.shields.io/badge/Planifi%C3%A9-f59e0b?style=flat-square) |
| **v2.0** | Centre de formation et réserves, sélections internationales, multilingue intégral et image Docker tout-en-un | ![Futur](https://img.shields.io/badge/Futur-64748b?style=flat-square) |

### Prochaines améliorations prévues

- 💼 **v1.1 — Marché des Transferts, Économie et Notifications** : système de transferts, prêts et échanges entre managers avec validation administrateur ; gestion économique par club (budgets, primes de classement et recettes de billetterie) ; et **Webhooks Discord / Telegram** pour publier automatiquement les résultats, chroniques et rappels de clôture des compositions.

- 📚 **v1.2 — Historique Multi-Saisons, Palmarès et Visuels pour Forums** : archives navigables des saisons passées, vitrine des trophées par club, records historiques des buteurs/passeurs/MVP, courbes d'évolution des notes après chaque `Rerater` et export en image PNG du *Onze de la Journée* et des tableaux de scores.

- 📡 **v1.3 — Matchday 2D et Multiplex de Journée en Direct** : tableau tactique 2D en direct synchronisé avec le WebSocket du Match Center, carte visuelle des tirs `xG` par zone du terrain et vue *Multiplex* pour suivre simultanément toutes les rencontres d'une journée en direct.

- 🌐 **v2.0 — Centre de Formation, Sélections et Infrastructure Tout-en-Un** : académie de jeunes talents et équipes réserves associées, convocations internationales pour des tournois de sélections, traduction intégrale de l'interface et du narrateur en plusieurs langues et déploiement en un clic via un conteneur Docker unifié (API + Web + PostgreSQL + Redis).

---

## 🎯 Point de Départ

**ESMS Modern** s'inscrit dans l'héritage d'**ESMS (*Electronic Soccer Management Simulator*)**, le simulateur de football historique en texte brut qui anime depuis plus de vingt ans des centaines de ligues en ligne et de communautés sur forums. Dans l'écosystème classique, toute la compétition reposait sur des binaires console en C (`esms`, `updtr`, `rerater`) et des fichiers texte à colonnes fixes : effectifs `.txt`, feuilles de match `*sht.txt`, matrices tactiques (`tactics.dat`), règlements (`league.dat`) et modèles de commentaires (`language.dat`).

Cette approche possédait des qualités essentielles à préserver coûte que coûte — légèreté, transparence, déterminisme et portabilité via `.txt` — mais présentait des frictions majeures pour gérer des ligues modernes :

- **Gestion manuelle sans interface visuelle** : rédiger des compositions à la main en texte brut, collecter les feuilles de chaque manager par e-mail ou sur forum et vérifier manuellement les suspendus, blessés ou formations illégales engendrait des erreurs fréquentes avant chaque journée. **ESMS Modern** remplace ce processus par un portail web complet doté d'un contrôle d'accès par rôles (`ADMIN`, `MANAGER` et `VIEWER`), d'une validation automatique et du secret des compositions adverses jusqu'au coup d'envoi.

- **Système de postes ancré dans le passé** : l'ESMS traditionnel utilisait un schéma réduit de 6 postes aux dépendances de côté rigides, sans attribut dédié à la vitesse. Nous introduisons ici un **Mode Moderne à 12 postes sans côté** (`GK, LI, DF, LD, DM, MI, MF, MD, EI, AM, ED, FW`) accompagné de l'attribut **Vitesse (`Vel`)**, sans pour autant abandonner les ligues classiques : chaque compétition peut également être configurée en **Mode Legacy FIFA** (6 postes et 27 colonnes exactes).

- **Règlement et réalisme tactique dépassés** : le moteur d'origine ne prenait pas en compte les règles actuelles du football professionnel (5 remplacements en 3 fenêtres + mi-temps, prolongation avec changement supplémentaire, intervention de la VAR ou analytique moderne). Le nouveau moteur intègre toutes ces mécaniques avec les métriques `xG`, `xA`, la note individuelle `1.0–10.0`, la répartition des attaques par couloirs et la fatigue progressive liée à l'endurance (`Sm`).

- **Ordres conditionnels limités et fragiles** : écrire des conditions à la main dans `*sht.txt` manquait d'intuitivité et s'exposait facilement aux erreurs de syntaxe. **ESMS Modern** ajoute un **parseur AST complet** acceptant des expressions composées (`ONCE`, `AND`, `OR`, `NOT`, parenthèses), appuyé par un constructeur visuel sur le tableau tactique qui génère toujours du code compatible `*sht.txt`.

- **Comptes rendus mécaniques et problème historique de confiance** : les rapports classiques répétaient des lignes très courtes et, comme les matchs tournaient sur le PC de l'administrateur, un doute planait toujours sur une éventuelle re-simulation jusqu'à obtenir un score favorable. Pour résoudre ces deux problèmes, le système associe une **Chronique Éditoriale journalistique** bien plus riche à un **Sceau Cryptographique HMAC-SHA256** chaîné qui empêche toute re-simulation et permet d'auditer n'importe quel résultat.

- **Outils fragmentés sur le cycle de saison** : auparavant, il fallait enchaîner des programmes externes pour bâtir les calendriers, gérer les coupes, lancer `updtr`, tenir l'infirmerie ou exécuter le `rerater` d'intersaison. Désormais, l'ensemble du cycle sportif cohabite sur une seule plateforme avec persistance transactionnelle ACID et import direct depuis **Transfermarkt** ou des fichiers `.txt`.

| Domaine | ESMS Classique (Console C) | ESMS Modern |
| :--- | :--- | :--- |
| **Interface** | Binaires CLI et édition manuelle en texte | Portail Web complet avec rôles (`ADMIN`, `MANAGER`, `VIEWER`) |
| **Système de postes** | 6 postes classiques avec côtés | **Mode Moderne (12 postes sans côté)** et **Mode Legacy FIFA (6 postes · 27 cols)** |
| **Attributs et règles** | Sans vitesse, 3 changements, sans VAR | Attribut **Vitesse (`Vel`)**, **5 changements en 3 fenêtres**, prolongation, tirs au but et **VAR** |
| **Ordres tactiques** | Syntaxe plate basique | **Parseur AST complet** (`ONCE`, `AND`, `OR`, `NOT`, parenthèses) + constructeur visuel |
| **Chronique du match** | Lignes courtes répétitives | **Chronique Éditoriale journalistique** (6 sections + rythme par 15') + **rapport `.txt`** |
| **Antifraude** | Confiance manuelle | **Sceau Cryptographique HMAC-SHA256** chaîné + verrouillage anti-re-simulation |
| **Clubs et tournois** | Calendriers externes manuels | Championnats, Coupes, Groupes + Tableaux style Champions et **import Transfermarkt** |

---

## 🧩 Modules Inclus

| Module | Description |
| :--- | :--- |
| 🏆 **Compétition** | ![Compétition](https://img.shields.io/badge/Classement%2C%20zones%2C%20s%C3%A9ries%2C%20groupes%2C%20tableaux%20et%20journ%C3%A9es-10b981?style=flat-square) |
| 📺 **Match Center** | ![Match Center](https://img.shields.io/badge/Scorebug%20TV%2C%20Chronique%20%C3%89ditoriale%2C%20Replay%20WebSocket%20et%20Sceau%20SHA--256-0ea5e9?style=flat-square) |
| 📋 **Tableau Tactique (12 Pos.)** | ![Tableau Tactique](https://img.shields.io/badge/Terrain%20Glisser--D%C3%A9poser%2C%20pr%C3%A9r%C3%A9glages%20et%20constructeur%20visuel%20d%27ordres%20AST-10b981?style=flat-square) |
| 👥 **Effectif (.txt)** | ![Effectif](https://img.shields.io/badge/Statistiques%20triables%20et%20export%20strict%2031%20%2F%2027%20colonnes-64748b?style=flat-square) |
| 🔐 **Configuration Initiale (`/setup-admin`)** | ![Configuration Initiale](https://img.shields.io/badge/Cr%C3%A9ation%20unique%20du%20premier%20Admin%20et%20verrouillage%20permanent%20Erreur%20404-ef4444?style=flat-square) |
| 🌍 **Admin · Compétitions** | ![Admin Compétitions](https://img.shields.io/badge/Championnats%2C%20Coupes%2C%20Champions%2C%20Playoffs%2C%20mod%C3%A8les%20et%20Transfermarkt-f59e0b?style=flat-square) |
| 🛡️ **Admin · Équipes** | ![Admin Équipes](https://img.shields.io/badge/Cr%C3%A9ation%20via%20.txt%20ou%20Transfermarkt%2C%20%C3%A9cussons%2C%20stades%20et%20managers-f59e0b?style=flat-square) |
| 📂 **Validateur de Compositions** | ![Validateur de Compositions](https://img.shields.io/badge/Contr%C3%B4le%20du%20dossier%20de%20journ%C3%A9e%2C%20Auto--Fix%20des%20erreurs%20et%20442T-0ea5e9?style=flat-square) |
| 📥 **Importer ESMS** | ![Importer ESMS](https://img.shields.io/badge/Import%20classique%20.txt%20%2F%20.dat%20avec%20diagnostic%20dry--run-64748b?style=flat-square) |
| ⚙️ **Paramètres** | ![Paramètres](https://img.shields.io/badge/Mode%20Modern%20%2F%20Legacy%2C%20matrice%20tactique%2C%20avantage%20domicile%20et%20r%C3%A8gles-64748b?style=flat-square) |
| ⚡ **updtr · Entre Journées** | ![updtr](https://img.shields.io/badge/R%C3%A9cup%C3%A9ration%20physique%20intelligente%20Ligue%20%2B%20Coupe%20et%20suspensions-10b981?style=flat-square) |
| 🏥 **Infirmerie** | ![Infirmerie](https://img.shields.io/badge/Gestion%20centralis%C3%A9e%20des%20blessures%20et%20r%C3%A9duction%20des%20journ%C3%A9es-ef4444?style=flat-square) |
| 📈 **Rerater et Saison** | ![Rerater](https://img.shields.io/badge/Progression%20par%20%C3%A2ge%20et%20poste%20avec%20cl%C3%B4ture%20de%20saison-f59e0b?style=flat-square) |

### Détail de chaque module

- 🏆 **Compétition** : page centrale de suivi sportif. Affiche l'en-tête *Hero* de la compétition avec barre de progression et leader actuel, le classement avec zones de montée/playoff/relégation et pastilles de forme (`V`/`N`/`D`), les classements par groupes et tableaux à élimination directe (brackets) le cas échéant, ainsi que le calendrier navigable par *Phase Aller*, *Phase Retour* et *Phase Finale* avec export du calendrier en PNG et téléchargement d'archives ZIP par journée.

- 📺 **Match Center** : centre d'analyse et de diffusion de chaque rencontre. Rassemble le bandeau TV (*Scorebug*), 12 barres comparatives de statistiques, la fiche officielle des compositions face à face au format ESMS, le certificat cryptographique antifraude auditable en direct, la **Chronique Éditoriale du Match** avec rythme offensif toutes les 15 minutes, la *feuille de stats* complète, le téléchargement du rapport `.txt` et le **Replay en Direct via WebSocket** avec réglage de vitesse et pause.

- 📋 **Tableau Tactique (12 Pos.)** : environnement tactique interactif permettant aux managers et administrateurs de préparer leurs compositions sans éditer de texte à la main. Glissez-déposez les joueurs sur le terrain à 12 postes sans côté (ou 6 en Mode Legacy), appliquez des préréglages (`4-3-3`, `4-2-3-1`, `4-4-2`, `3-5-2`), définissez la tactique de base, l'agressivité (`AGG 1–20`), le tireur de penalties (`PK`), gérez les remplaçants réglementaires et construisez visuellement des ordres conditionnels AST ou collez/téléchargez des fichiers `*sht.txt`.

- 👥 **Effectif (.txt)** : fiche officielle de vestiaire de chaque club. Inclut les indicateurs agrégés (nombre de joueurs, âge moyen, forme physique moyenne, meilleur buteur et disponibilités), un tableau complet triable par hiérarchie de postes (`GK → FW`) ou par n'importe quel attribut/statistique, l'édition rapide du code court (`abbr`) pour les administrateurs, la prévisualisation intégrée et l'export strict au format `.txt` de 31 colonnes (Modern) ou 27 colonnes (Legacy).

- 🔐 **Configuration Initiale (`/setup-admin`)** : gardien de sécurité du premier démarrage. Lorsque la base de données ne contient aucun compte `ADMIN`, toute visite est automatiquement redirigée vers le formulaire de création de l'administrateur principal ; dès que ce compte est créé, la route web et les endpoints `GET`/`POST /api/auth/setup-admin` sont verrouillés définitivement en renvoyant **HTTP 404 Not Found**.

- 🌍 **Admin · Compétitions** : centre de conception et de gouvernance des tournois. Permet de créer des championnats (aller simple / aller-retour), des coupes à élimination directe ou en aller-retour et des tournois mixtes Groupes + Phase Finale (y compris au format Ligue des Champions), configurer les zones et playoffs échelonnés, enregistrer des modèles réutilisables, générer des calendriers automatiques ou manuels, passer à la phase suivante, gérer les montées/descentes et importer des divisions entières depuis Transfermarkt.

- 🛡️ **Admin · Équipes** : gestionnaire global des clubs de toute la plateforme. Permet de filtrer les clubs par compétition, créer des équipes en téléversant des fichiers `.txt` classiques ou en les important depuis Transfermarkt, rechercher automatiquement les écussons, modifier le code court (`abbr`), le stade et le manager assigné, et suivre la taille de chaque effectif.

- 📂 **Validateur de Compositions** : intégré directement dans la barre de chaque journée pour les administrateurs gérant des feuilles `*sht.txt` locales. Permet d'ouvrir le dossier de la journée dans le système d'exploitation, de valider d'un coup toutes les équipes en les classant en `OK`, `Erreurs` ou `KO` (forfait), d'inspecter chaque infraction précise, de corriger automatiquement les erreurs avec **Auto-Fix** et de générer la composition réglementaire `442T` pour les équipes en état `KO`.

- 📥 **Importer ESMS** : couche anticorruption conçue pour migrer des ligues historiques sans risque. Permet d'importer des effectifs classiques (`25/27/31` colonnes), feuilles `*sht.txt`, `tactics.dat` et `league.dat` en lançant d'abord un diagnostic **`dry-run`** qui détecte le format, les avertissements et les correspondances avant de confirmer l'enregistrement en base.

- ⚙️ **Paramètres** : panneau de réglage fin du simulateur par compétition. Contrôle le mode de moteur (`MODERN` ou `LEGACY`), les limites minimale et maximale de remplaçants, l'activation des prolongations et tirs au but, l'avantage du terrain, la matrice complète des bonus tactiques ainsi que la cadence et les tranches d'âge/poste du `Rerater`.

- ⚡ **updtr · Entre Journées** : remplace l'exécutable classique `updtr` par un tableau de bord centralisé qui identifie quels clubs ont disputé le Championnat, la Coupe ou ont été au repos sur la période, applique une récupération complète (`FULL`) ou standard selon la participation, décompte les suspensions et consigne la traçabilité (`+Fit`) par équipe.

- 🏥 **Infirmerie** : tableau médical unifié de toute la plateforme pour suivre les joueurs blessés (`Inj > 0`), appliquer des durées minimales configurables et réduire les journées de blessure ou valider les retours de façon ordonnée entre les journées.

- 📈 **Rerater et Saison** : automatise la clôture des cycles et des saisons. Exécute les progressions et régressions de notes selon les tranches d'âge et de poste avec verrou anti-doublon pour éviter d'exécuter deux fois la même période, et gère le vieillissement ainsi que la transition propre vers la nouvelle saison.

---

## ✨ Nouveautés Principales

### 1. Moteur de Simulation Déterministe Dual (`Modern` et `Legacy FIFA`)

Le cœur de `packages/esms_engine` est un moteur écrit en Python pur, sans couplage au web ni à la base de données, totalement déterministe à partir de sa graine (`seed`) :

- **Deux modes réglementaires sélectionnables par compétition** :

  - **Mode Moderne** : 12 postes sans côté (`GK`, `LI`, `DF`, `LD`, `DM`, `MI`, `MF`, `MD`, `EI`, `AM`, `ED`, `FW`), attribut `Vel` (vitesse de débordement, repli défensif et duels sur les ailes), export strict en **31 colonnes `.txt`**, et règle FIFA des **5 remplacements en 3 fenêtres** plus la mi-temps et un changement supplémentaire en prolongation.

  - **Mode Legacy FIFA** : compatibilité directe avec les communautés classiques à **6 postes**, **27 colonnes `.txt`** et bancs allant jusqu'à **12 remplaçants**.

- **Dynamique réaliste du match** : duel territorial dans les trois couloirs (*Aile Gauche*, *Axe Central*, *Aile Droite*), impact tactique de la matrice de confrontation et de l'agressivité (`AGG 1–20`), fatigue progressive liée à `Sm` qui influence le rendement et le `Fit` final, discipline `+2 / +10 DP` avec cumul de suspensions (`SUS`), rebonds, seconds ballons, sorties du gardien, blessures et réactions du banc.

- **VAR typée et analytique avancée** : véritables vérifications VAR (but refusé, penalty confirmé ou annulé, révision pour carton rouge direct), calcul des buts attendus (`xG`) et passes décisives attendues (`xA`), note individuelle `1.0–10.0` et désignation automatique de l'homme du match (**MVP / `MoM`**).

### 2. Parseur AST d'Ordres Conditionnels et Secret Tactique

Les consignes de banc ne sont plus de fragiles chaînes de texte : elles sont compilées dans un **Arbre Syntaxique Abstrait (AST)** :

- Prend en charge les actions `TACTIC`, `SUB`, `CHANGEPOS`, `CHANGEAGG` et `CHANGEPK` combinées au modificateur `ONCE` (exécution unique) et à une logique booléenne complète (`AND`, `OR`, `NOT` et parenthèses).

- Supporte des prédicats avancés comme la minute (`MIN`), l'écart au score (`SCORE`), la fatigue (`FITNESS`), les expulsions de son équipe ou adverses (`TEAM_RED`, `OPP_RED`), le temps additionnel (`ADDED_TIME`), la phase (`PHASE`) et le tireur de penalties (`PK_TAKER`).

- Inclut un constructeur visuel pas à pas sur le tableau tactique, une compatibilité copier-coller / téléchargement avec le format `*sht.txt` classique et un **secret d'avant-match** garanti par l'API pour qu'aucun manager rival ne puisse consulter les tactiques envoyées avant le coup d'envoi.

### 3. Chronique Journalistique Éditoriale et Rapport Officiel `.txt`

Le service `match_report_service.py` combiné à `narrator.py` sublime la présentation de chaque rencontre dans deux formats simultanés :

- **Chronique Éditoriale sur le portail web** : génère un titre contextuel (sensible aux remontées, buts précoces, buts dans le temps additionnel, prolongations, doublés, triplés et jokers sortis du banc), des étiquettes narratives, un avant-match tactique avec le profil de l'arbitre, **6 sections de prose journalistique** (*Verdict et physionomie générale*, *Récit du match*, *Duel tactique et lecture de jeu*, *Les hommes en vue*, *Arbitrage, discipline et bancs* et *Fiche des buteurs*) ainsi qu'une barre de **Rythme Offensif par tranches de 15 minutes**.

- **Rapport Classique ESMS `.txt`** : conserve la structure emblématique des compositions face à face et du minute par minute prêt à être publié sur les forums, enrichi d'un *Avant-match*, de lectures tactiques à la mi-temps et au coup de sifflet final, d'une colonne ASCII de *Rythme* et de la section *L'Analyse du Chroniqueur*.

### 4. Sceau Cryptographique Antifraude (ESMS Security Seal)

Pour garantir l'intégrité sportive dans toutes les ligues en ligne :

- Chaque match simulé reçoit un sceau **HMAC-SHA256** unique chaîné au match précédent de la même compétition (*Hash Chain*), accompagné de l'empreinte cryptographique des effectifs et compositions d'avant-match ainsi que du score et de la chronique finale.

- Le backend bloque toute re-simulation d'un match déjà disputé et comptabilise toute tentative bloquée.

- N'importe quel utilisateur peut cliquer sur **Auditer le Sceau en Direct** dans le Match Center ou coller un fichier `.txt` exporté afin de vérifier que le rapport correspond exactement à la simulation officielle et n'a subi aucune altération.

### 5. Moteur Complet de Compétitions, Tableaux et Import depuis Transfermarkt

- **Formats pris en charge nativement** : Championnats en aller simple ou aller-retour (calendrier équilibré par algorithme de Berger), Coupes à élimination directe (match unique ou aller-retour avec prolongation et tirs au but), tournois **Phase de Groupes + Élimination Directe** (incluant le format *Ligue des Champions* à poule unique de 32 équipes, 8 journées, Top 8 directement en 8es + 16 équipes en barrages) et **Playoffs échelonnés** (avec zones configurables de montée directe, exemption du 1er tour BYE, barrages de maintien et relégation directe).

- **Gestion souple** : génération automatique ou programmation manuelle journée par journée, enregistrement de **modèles de tournoi réutilisables**, export du calendrier en **image PNG** prête pour les forums et téléchargement en **ZIP** de toute la journée (rapports + effectifs mis à jour).

- **Passerelle Transfermarkt et fichiers classiques** : analyse des divisions complètes ou des clubs individuels à partir d'URLs Transfermarkt (récupérant écussons, stades, managers et effectifs aux notes calibrées), en plus d'un import classique avec `dry-run` (`25/27/31` cols, `*sht.txt`, `.dat`) et d'un **Validateur de Dossier de Compositions** qui vérifie les feuilles locales (`OK` / `Erreurs` / `KO`), corrige les fautes automatiquement (`Auto-Fix`) et génère une composition réglementaire `442T` pour les clubs absents.

### 6. Cycle Complet de Saison et Démarrage Propre (`/setup-admin` + `404`)

- **Outils intégrés entre journées et saisons** :

  - **`updtr` centralisé** : applique une récupération physique intelligente en différenciant les clubs engagés sur deux tableaux (Championnat + Coupe) des clubs au repos, avec traçabilité (`+Fit`).

  - **Infirmerie** : panneau dédié pour suivre les blessés, réduire les journées d'indisponibilité selon des règles configurables et gérer les retours médicaux.

  - **`Rerater` et Clôture de Saison** : progressions et régressions configurables par poste et par âge avec verrou anti-doublon par cycle et transition propre vers la saison suivante.

- **Sécurité dès la première seconde** : le projet est livré entièrement vierge, sans ligue de démonstration ni compte par défaut. Lors de la première visite, le portail détecte l'absence d'administrateur et redirige vers `/setup-admin` ; une fois le compte principal créé, la route web ainsi que les endpoints `/api/auth/setup-admin` renvoient définitivement une **Erreur 404**.

---

## 🖼️ Visite Guidée du Portail Web

### 🔐 1. Premier Démarrage Sécurisé (`/setup-admin`) et Verrouillage 404

Lors d'un démarrage sur une base de données vide, le portail détecte qu'aucun administrateur n'existe et redirige automatiquement vers `/setup-admin`. Une fois le compte principal créé, la route web ainsi que `GET` et `POST /api/auth/setup-admin` renvoient définitivement **HTTP 404 Not Found**.

![Formulaire Initial de Création d'Administrateur](docs/screenshots/01-setup-admin.png)

---

### 🏆 2. Portail de Compétition (`Compétition`)

- En-tête **Hero** avec barre de progression de la saison et carte du leader actuel.

- Classement interactif avec écussons, zones configurables de montée/playoff/relégation, différence de buts colorée et pastilles de série (`V` / `N` / `D`).

- Navigation par phases (*Phase Aller*, *Phase Retour*, *Phase Finale*), sélecteur journée par journée, téléchargement de l'**image PNG du calendrier**, de l'**archive ZIP de la journée** et validateur de dossier de compositions.

![Portail de Compétition et Journées](docs/screenshots/02-competition-hub.png)

---

### 📺 3. Match Center, Sceau SHA-256 et Chronique Éditoriale (`Match Center`)

- **Scorebug Broadcast** avec 12 barres comparatives, fiche officielle des compositions ESMS côte à côte et journal des remplacements.

- **Certificat Cryptographique d'Unicité** avec audit en direct et vérificateur de rapports `.txt`.

- **Chronique Éditoriale du Match** avec avant-match, 6 blocs d'analyse, rythme par tranches de 15 minutes, *feuille de statistiques* complète et **Replay en Direct via WebSocket** (`1x`, `2x`, `5x` ou instantané).

![Match Center avec Scorebug Broadcast, Sceau SHA-256 et Chronique Éditoriale](docs/screenshots/03-match-center-chronicle.png)

---

### 📄 Anatomie du Rapport Officiel (`.txt`) — Améliorations par rapport à ESMS Classique

En plus de la vue interactive dans le Match Center, chaque match continue de générer son fichier **`.txt` téléchargeable** prêt à être publié sur les forums. Voici des **extraits réels générés par le moteur** *(produits en espagnol dans la `v1.0` ; le narrateur multilingue complet est prévu pour la `v2.0`)* illustrant les améliorations par rapport au rapport classique :

#### 1. Fiche de Compositions à 12 Postes et Avant-Match

```plaintext
================================================================================================
ESMS MATCH REPORT - PRIMERA DIVISIÓN
Primera División, Valencia Nova CF vs. Apes United Classic (Liga Regular)
================================================================================================

                     Valencia Nova CF  |  Apes United Classic
                            4-1-3-2 N  |  4-1-3-2 N
                           Mister VAL  |  Mister APE
                                       |
                          VAL GK 1 GK  |  GK APE GK 1
                          VAL DF 1 LI  |  LI APE DF 1
                          VAL DF 2 DF  |  DF APE DF 2
                          VAL LD 1 DF  |  DF APE LD 1
                          VAL LI 1 LD  |  LD APE LI 1
                          VAL AM 1 DM  |  DM APE AM 1
                          VAL MF 1 MI  |  MI APE MF 1
                          VAL DM 1 MF  |  MF APE DM 1
                          VAL MI 1 MD  |  MD APE MI 1
                          VAL EI 1 FW  |  FW APE EI 1
                          VAL FW 1 FW  |  FW APE FW 1
                                       |
                          VAL GK 2 SUB |  SUB APE GK 2
                          ...          |  ...

Estadio:  N/A
Managers: Mister VAL (VAL) vs. Mister APE (APE)
Árbitro:  Soto Grado (España)

------------------------------------------------------------------------------------------------
ANTESALA DEL ENCUENTRO
------------------------------------------------------------------------------------------------
Todo preparado sobre el césped para el pulso entre Valencia Nova CF y Apes United Classic,
en duelo correspondiente a la Liga Regular de Primera División. En las áreas técnicas,
Mister VAL ordena a Valencia Nova CF bajo un 4-1-3-2 N de equilibrio táctico (N), mientras
Mister APE replica al frente de Apes United Classic con un 4-1-3-2 N enfocado en equilibrio
táctico (N). El arbitraje corre a cargo de Soto Grado, un colegiado dialogante, deja jugar
cuando hay ventaja.
```

**Ce qui s'améliore par rapport à ESMS classique :** il conserve la présentation emblématique des onzes face à face (`GK | GK`, `SUB | SUB`) afin que tout vétéran retrouve ses repères, tout en ajoutant le dispositif détecté automatiquement (`4-1-3-2 N`), les **12 postes sans côté** (`LI`, `LD`, `DM`, `MI`, `MD`, `EI`), les informations de stade/managers/arbitre et un **Avant-match éditorial** qui met en perspective les choix tactiques et le profil arbitral avant la 1re minute.

#### 2. Chronique Minute par Minute Style ESMS+, Actions Enchaînées et Lecture à la Mi-Temps

```plaintext
Min. 41 :(val) VAL LI 1 acelera por la banda derecha y quiebra a APE DF 2.
          ...  Mete un centro raso y tenso al área pequeña.
          ...  VAL FW 1 ataca el envío al primer toque.
          ...  ¡TRALLAZO AL LARGUERO DE VAL FW 1!
          ...  APE GK 1 había volado sin llegar al cuero.
          ...  La pelota vuelve dividida al corazón del área.
          ...  ¡Balón suelto tras el rechace defensivo!
          ...  VAL MI 1 huele sangre y se abalanza sobre el cuero.
          ...  ¡Zarpazo a bocajarro de VAL MI 1 tras el balón dividido!
          ...  APE GK 1 responde con reflejos puros y bloca a bocajarro.
Min. 45 :(REF) El cuarto árbitro muestra el luminoso: habrá 1 minuto de añadido.
          ...  Tiempo añadido por lesiones, los cambios.

*************    Liga Regular Descanso    ****************
Resultado al descanso: Valencia Nova CF 1-0 Apes United Classic
Al descanso manda Valencia Nova CF (1-0) tras una primera mitad con 8 remates locales por 3
visitantes; Mister APE tendrá que agitar el vestuario.

Min. 57 :(REF) VAL DF 1 barre tarde sobre APE AM 1.
          ...  ¡Soto Grado abre los brazos y grita: juegue!
          ...  Aplica la ley de la ventaja para Apes United Classic.
          ...  APE DM 1 abre hacia la carrera de APE MI 1 en la banda derecha.
          ...  Centro llovido al punto de penalti.
          ...  APE EI 1 se eleva buscando conectar de primeras.
          ...  ¡VAL MI 1 se lanza en plancha y despeja el centro!
Min. 58 :(val) VAL DM 1 temporiza en la medular y cambia hacia VAL MF 1.
          ...  VAL MI 1 filtra un balón tenso al espacio.
          ...  VAL FW 1 arma el golpeo con todo dentro del área.
          ...  ¡APE AM 1 se lanza a ras de césped y tapona!
          ...  ¡CÓRNER!
          ...  VAL DM 1 pone rosca cerrada al primer palo.
          ...  ¡Cabezazo imperial directo a la escuadra!
          ...  ¡GOOOOOL de VAL FW 1! Valencia Nova CF celebra el tanto.
          ...  ¡Doblete letal de VAL FW 1!
          ...  Valencia Nova CF 2-0 Apes United Classic ...
```

**Ce qui s'améliore par rapport à ESMS classique :** contrairement aux actions isolées de 2 lignes de l'ancien ESMS, les phases de jeu s'**enchaînent avec une continuité réaliste** (frappe sur la transversale → ballon qui traîne → reprise à bout portant ; faute → règle de l'avantage `(REF)` → centre dans la surface ; tir contré → corner → coup de tête), la raison réelle du **temps additionnel** est précisée, des **notes contextuelles sur les buts** sont ajoutées (doublés, remontées, buts dans les arrêts de jeu ou de remplaçants) ainsi qu'une **analyse tactique à la mi-temps et à la fin du match** fidèle à la physionomie réelle.

#### 3. Feuille de Statistiques Étendue (`Vel`, `Sot`, `ABs`, `Fit`, `Rat`) et Rythme Offensif avec Barres ASCII

```plaintext
<<< ESTADISTICAS INDIVIDUALES - LOCAL: Valencia Nova CF (VAL) >>>
------------------------------------------------------------------------------------------------
Name                 Pos     St Tk Ps Sh Sm Vel | Min Sav Con Ktk Kps Ass Sht Sot Gls Yel Red Inj  KAb  TAb  PAb  SAb  Fit  Rat
-------------------------------------------------------------------------------------------------------------------------------
VAL GK 1             GK      16  2  3  2 58  10 |  92   3   0   0   0   0   0   0   0   0   0   0  +42   +0   +0   +0  94%  8.1
VAL LD 1             DF       2 15 13  8 69  17 |  70   0   0   0   0   0   0   0   0   2   1   0   +0  -12   +0   +0  82%  4.9
VAL DM 1             MF       2 14 16  7 74  13 |  92   0   0   0   4   1   0   0   0   1   0   0   +0   +0  +24   +0  80%  7.8
VAL MI 1             MD       2  9 16 12 68  16 |  92   0   0   2   4   1   2   2   0   0   0   0   +0  +24  +28   +2  78%  8.8
VAL FW 1             FW       2  4 11 18 62  16 |  92   0   0   0   0   0   8   3   2   0   0   0   +0   +0   +0  +31  78%  9.3

RITMO OFENSIVO POR TRAMOS DE 15 MINUTOS
------------------------------------------------------------------------------------------------
Tramo                 VAL (Tiros/Goles)      APE (Tiros/Goles)   Pulso
------------------------------------------------------------------------------------------------
01-15'                            2 / 0                  0 / 0   [####.] VAL
16-30'                            4 / 1                  1 / 0   [#####] VAL
31-45'+                           2 / 0                  2 / 0   [==·==] Par
46-60'                            3 / 1                  0 / 0   [#####] VAL
61-75'                            2 / 0                  1 / 0   [###..] VAL
76-90'+                           0 / 0                  4 / 0   [#####] APE
```

**Ce qui s'améliore par rapport à ESMS classique :** la *feuille de statistiques* affiche d'un coup d'œil les nouveaux attributs (`Sm`, `Vel`), les tirs cadrés (`Sot`), la variation exacte des points d'aptitude gagnés ou perdus pendant la rencontre (`KAb`, `TAb`, `PAb`, `SAb`), la forme finale (`Fit`) et la note sur `1.0–10.0` (`Rat`). Elle ajoute en outre un tableau de **Rythme Offensif par tranches de 15 minutes** avec barres ASCII permettant de lire en texte brut les bascules de domination (par exemple le siège visiteur entre `76-90'+` après l'expulsion locale à la `70'`).

#### 4. L'Analyse du Chroniqueur et Certificat Cryptographique Antifraude

```plaintext
================================================================================================
EL ANALISIS DEL CRONISTA (RESUMEN EDITORIAL)
------------------------------------------------------------------------------------------------
VALENCIA NOVA CF SACA COLMILLO CON UNO MENOS PARA IMPONERSE POR 2-0
Primera División · Liga Regular · MVP: VAL FW 1 (VAL)
Claves: Resistencia en inferioridad | Doblete de VAL FW 1 | 4 remates al palo | MVP: VAL FW 1
------------------------------------------------------------------------------------------------
[VEREDICTO Y PULSO GENERAL]
Triunfo solvente y de enorme madurez competitiva de Valencia Nova CF (VAL) por 2-0 frente
a Apes United Classic (APE), que nunca bajó los brazos. La claridad en los metros finales
y el rigor en el repliegue terminaron decantando una contienda muy exigente del lado local.

[DUELO DE PIZARRAS Y LECTURA TÁCTICA]
En las pizarras, Mister VAL apostó de salida con VAL por un 4-1-3-2 N basado en un bloque
equilibrado (Normal), mientras que Mister APE contrarrestó con APE disponiendo un 4-1-3-2 N...

================================================================================================
CERTIFICADO DE INTEGRIDAD Y UNICIDAD ANTIFRAUDE (ESMS SECURITY SEAL)
------------------------------------------------------------------------------------------------
Mejor Jugador del Partido (MVP) : VAL FW 1 (VAL)
Semilla determinista ESMS       : 42
Sello Criptografico de Unicidad : ESMS-SEAL-6A87-0932-DFD2-7302
Eslabon de Cadena en Competicion: GENESIS-0000-0000-0000 (Simulacion #1)
Ejecucion e Inmutabilidad       : Generacion Unica #1 (Intentos de re-simulacion bloqueados: 0)
Huella Pre-Partido (Onces/Hab.) : SHA256-38f93b2e5af8b051f6a2a96c / SHA256-b47d46c6b2d8422aa5611ff1
Huella de Cronica y Marcador    : SHA256-ebe424306dc362f8166f392b
Verificacion Antifraude         : CERTIFICADO VERIFICADO - SIMULACION UNICA
================================================================================================
```

**Ce qui s'améliore par rapport à ESMS classique :** le fichier `.txt` se clôt par une **chronique journalistique complète** prête à être copiée-collée directement sur le forum de la communauté (titre dynamique, mots-clés et 6 sections rédigées en cohérence avec les faits de match), suivie du **Certificat Cryptographique `ESMS SECURITY SEAL`**, comprenant le sceau HMAC-SHA256, le maillon chaîné de la compétition et les empreintes SHA-256 des compositions et du score afin que chaque manager puisse vérifier que la rencontre n'a été simulée qu'une seule fois et n'a pas été falsifiée.

---

### 📋 4. Tableau Tactique Interactif (`Tableau Tactique (12 Pos.)`)

- Terrain graphique **Glisser-Déposer** sur les 12 postes sans côté avec préréglages tactiques (`4-3-3`, `4-2-3-1`, `4-4-2`, `3-5-2`), *Auto XI*, agressivité (`AGG 1–20`), tireur de penalties (`PK`) et banc réglementaire (`5–12` remplaçants).

- **Constructeur visuel d'ordres conditionnels (AST DSL)** et import/export direct au format `*sht.txt`.

- Secret d'avant-match : les compositions envoyées restent invisibles pour l'adversaire jusqu'à la simulation.

![Tableau Tactique Interactif à 12 Postes](docs/screenshots/04-tactics-board.png)

---

### 👥 5. Effectif et Export `.txt` (`Effectif (.txt)`)

- En-tête de vestiaire avec les indicateurs du club (*Effectif Actif*, *Âge Moyen*, *Forme Physique*, *Meilleur Buteur* et *Disponibilité*).

- Tableau triable par hiérarchie de postes (`GK → FW`) ou par toute statistique individuelle, avec aperçu intégré et export direct au format `.txt` de 31 ou 27 colonnes.

![Effectif du Club et Export .txt](docs/screenshots/05-squad-roster.png)

---

### ⚙️ 6. Suite d'Administration (`Gestion · ADMIN Uniquement`)

En vous connectant en tant qu'`ADMIN`, le bloc **`GESTION`** apparaît dans la barre de navigation avec les 7 panneaux administratifs nécessaires pour diriger aussi bien un championnat entre amis qu'une pyramide complète de divisions, coupes nationales et compétitions continentales.

![Panneau d'Administration des Compétitions et Transfermarkt](docs/screenshots/06-admin-competitions.png)

#### Comment créer un Championnat (Divisions, Phases, Zones et Playoffs)

Dans **Admin · Compétitions**, sélectionnez le type **Championnat Régulier / Division** et configurez étape par étape :

1. **Identité et moteur ESMS** : définissez le nom de la division (par exemple *Première Division*), un `slug` facultatif et choisissez le mode du moteur : **Mode Moderne** (`12` postes · `31` colonnes) ou **Mode Legacy FIFA** (`6` postes · `27` colonnes · jusqu'à `12` remplaçants).

2. **Format des phases et calendrier** : choisissez entre **Aller Simple** (`LEAGUE_SINGLE`), **Aller-Retour** (`LEAGUE_DOUBLE`, généré avec l'algorithme équilibré de Berger alternant domicile/extérieur) ou **Nombre de journées personnalisé**. Vous pouvez également décider si le calendrier est généré automatiquement à la création ou en mode **Manuel journée par journée** pour apparier chaque journée à votre guise depuis le tableau de bord.

3. **Zones de Classement et Playoffs Échelonnés** : définissez le nombre de places pour les **Montées directes**, les **Playoffs exemptés de 1er tour (BYE)**, les **Playoffs jouant le 1er tour**, les **Barrages de maintien** et les **Relégations directes** (inclut un préréglage rapide *Playoff Échelonné* `2 dir. · 3e–4e BYE · 5e–8e`). Le classement colore automatiquement chaque zone et génère le tableau de playoff prévu le cas échéant.

4. **Sélection des participants et montées/descentes** : cochez les clubs participants (vous pouvez filtrer des clubs d'autres compétitions ou créer de nouvelles équipes par la suite). Une fois le championnat terminé, des commandes dédiées permettent d'exécuter les **montées et relégations** entre divisions régulières sans mélanger les coupes.

#### Comment créer des Coupes, Tournois Groupes + Phase Finale (Champions) et Modèles

Dans **Admin · Compétitions**, sélectionnez **Coupe / Tournoi** pour concevoir des compétitions sur mesure :

1. **Élimination directe (`KNOCKOUT_SINGLE` / `KNOCKOUT_DOUBLE`)** : définissez le nombre de participants et configurez chaque tour éliminatoire (Huitièmes, Quarts, Demi-finales et Finale), en choisissant individuellement quels tours se jouent en **Aller-Retour** et lesquels en **Match Unique** (par exemple, tours en aller-retour et Finale en match unique avec prolongation et tirs au but).

2. **Phase de Groupes + Élimination Directe (`GROUPS_THEN_KNOCKOUT`)** :

   - Prend en charge aussi bien les **groupes multiples classiques** (ex. 4 groupes de 4 équipes) que la **Poule Unique style Ligue des Champions** (ex. 32 équipes, 8 journées en classement unique, Top 8 qualifiés directement en Huitièmes + 16 clubs en Tour de Barrage / Play-off).

   - Configurez la taille des groupes, le calendrier des poules (aller simple, aller-retour ou journées personnalisées), le nombre de qualifiés directs et de barragistes par groupe, ainsi que des croisements fixes ou un tirage aléatoire.

   - Génère automatiquement le **Tableau Préétabli (Bracket)** où chaque confrontation affiche les emplacements de qualification et, dès qu'une phase s'achève, le bouton **Passer à la Phase / Tour Suivant** détermine les qualifiés et crée les matchs du tour suivant.

3. **Modèles réutilisables de tournoi** : cochez *Enregistrer ce format comme modèle réutilisable* lors de la création de n'importe quel championnat ou coupe (par exemple *Format Coupe Nationale* ou *Champions 32*) pour réutiliser ou ajuster cette structure lors des saisons suivantes en un clic.

4. **Tours manuels et gestion du calendrier** : si vous préférez des tirages en direct ou des calendriers personnalisés, activez **Manuel journée par journée / tour par tour** et utilisez `+ Programmer Journée / Tour Manuel` sur le tableau de bord pour apparier les équipes disponibles (en 1 match ou aller-retour), ou supprimez et régénérez tout le calendrier si vous devez encore ajuster les participants.

![Constructeur de Coupes, Phase de Groupes et Tableau d'Élimination Directe](docs/screenshots/07-admin-cup-groups.png)

#### Comment importer des Ligues entières et des Équipes depuis Transfermarkt

ESMS Modern intègre un véritable importateur **Transfermarkt** à deux niveaux pour remplir vos compétitions d'effectifs réalistes en quelques minutes :

- **Importer une division complète depuis Transfermarkt (dans `Admin · Compétitions`)** :

  1. Collez l'URL officielle de la compétition Transfermarkt dans le champ inférieur (par exemple : `https://www.transfermarkt.es/laliga/startseite/wettbewerb/ES1`).

  2. Cliquez sur **Analyser la Division Transfermarkt** : le backend récupère les clubs de la division et affiche un tableau interactif avec chaque équipe, son écusson et une abréviation suggérée (`abbr`).

  3. Cochez ou décochez les clubs à importer et modifiez toute abréviation (`abbr`) avant confirmation.

  4. Cliquez sur **Créer un Nouveau Championnat** : le système crée la compétition, importe automatiquement les effectifs des clubs sélectionnés (en convertissant les postes Transfermarkt vers le système ESMS `GK..FW` et en calibrant les notes `St/Tk/Ps/Sh/Sm/Vel/Ag` à partir du profil et de la valeur marchande), complète écussons/stades et génère le calendrier si l'option est cochée.

- **Importer des clubs individuels depuis Transfermarkt ou depuis `.txt` (dans `Admin · Équipes`)** :

  1. Collez l'URL d'un club précis sur Transfermarkt et cliquez sur **Prévisualiser le Club** : vous verrez la liste complète des joueurs avec âge, nationalité, poste converti en ESMS, valeur marchande et notes suggérées, ainsi que le **stade** et l'**écusson** détectés automatiquement.

  2. Ajustez l'abréviation (`abbr`), la ligue de destination ou les informations du club et validez ; l'équipe est immédiatement prête à jouer et vous pouvez exporter son effectif en `.txt` (31 ou 27 colonnes) à tout moment depuis **Effectif (.txt)**.

  3. Si vous disposez déjà de clubs issus d'une ancienne communauté ESMS, vous pouvez également les ajouter en téléversant directement leur fichier **`.txt` classique** (avec détection des doublons et conversion automatique) ou utiliser le bouton **Écusson** dans le tableau des équipes pour rechercher et attribuer l'écusson officiel Transfermarkt à n'importe quel club existant.

![Gestion Globale des Équipes, Montées/Descentes et Import Transfermarkt ou .txt](docs/screenshots/08-admin-teams-transfermarkt.png)

#### Exploitation d'une Journée et Maintenance de Saison

- **Contrôle du dossier de compositions par journée** : depuis la carte de chaque journée, l'administrateur dispose de **Ouvrir le Dossier**, **Vérifier les Compositions** (classe chaque club en `OK`, `Erreurs` ou `KO` en indiquant les anomalies exactes, avec un bouton **Corriger** pour la réparation automatique et **Générer 442T** pour les clubs forfaits) et **Simuler la Journée X** pour exécuter en lot tous les matchs en attente.

- **Paramétrage avancé du simulateur (`Paramètres`)** : permet de basculer entre préréglages (*ESMS Moderne*, *Legacy FIFA*, *ESMS Classique 1999*), d'ajuster l'avantage domicile, les remplacements, les règles VAR/discipline, la progression des `ABs`, la matrice tactique ainsi que l'import/export de `league.dat`.

![Paramètres du Simulateur — Préréglages, Moteur, VAR et Matrice Tactique](docs/screenshots/09-admin-settings-tactics.png)

- **Récupération entre journées (`updtr`), Infirmerie et `Rerater`** : applique une récupération physique en distinguant les clubs ayant joué récemment de ceux au repos, surveille les joueurs fatigués, blessés (`bl.`) et suspendus (`susp.`), télécharge les effectifs en ZIP et exécute le changement de cycle ou de saison dans **Rerater et Saison**.

![Tableau de Bord Centralisé updtr — Récupération Physique Entre Journées et Suivi des Effectifs](docs/screenshots/10-admin-updtr-recovery.png)

---

## 🔧 Prérequis

1. 🐍 **Python 3.11 ou supérieur** ([python.org](https://www.python.org/downloads/) — cochez *"Add Python to PATH"* sous Windows).

2. 🟢 **Node.js 20 LTS ou supérieur** ([nodejs.org](https://nodejs.org/)).

3. 🐳 **Docker Desktop** *(facultatif, uniquement si vous souhaitez utiliser PostgreSQL 16 + Redis 7 au lieu de SQLite local)*.

---

## 🚀 Démarrage Rapide en Local (1-Clic sous Windows)

Pensé pour qu'il vous suffise d'installer Python et Node.js puis de lancer le script :

1. Clonez ou téléchargez le dépôt.

2. Double-cliquez sur **`start-local.bat`** (ou exécutez `.\start-local.ps1` dans PowerShell).

```powershell
git clone https://github.com/ddomene/esms-modern.git
cd esms-modern
.\start-local.ps1
```

Le script automatise toute la procédure :

- Détecte le Python du système et crée `.venv` automatiquement *(sans nécessiter `uv`)*.

- Vérifie une par une toutes les bibliothèques Python requises et **installe automatiquement celles qui manquent**.

- Installe `node_modules` dans `apps/web` s'ils n'existent pas encore.

- Démarre le backend FastAPI sur `http://127.0.0.1:8000` (en créant automatiquement les tables vides dans `esms_dev.db`).

- Démarre le portail web sur `http://localhost:5173` et ouvre `/setup-admin` pour créer votre compte administrateur.

Paramètres facultatifs disponibles :

```powershell
.\start-local.ps1 -ApiPort 8000 -WebPort 5173   # Changer les ports
.\start-local.ps1 -ForceRestart                 # Redémarrer les processus précédents sur ces ports
.\start-local.ps1 -NoBrowser                    # Ne pas ouvrir le navigateur automatiquement
.\start-local.ps1 -SeedDemo                     # Facultatif : charger une ligue de démonstration
```

---

## 🛠️ Installations Alternatives

### 1. Environnement Complet avec Docker Compose (PostgreSQL 16 + Redis 7 + Worker ARQ)

```bash
cp .env.example .env
docker compose up -d
uv sync --dev
cd apps/api && uv run alembic upgrade head && cd ../..

# Terminal 1 : API FastAPI
uv run uvicorn esms_api.main:app --reload --port 8000

# Terminal 2 : Worker ARQ (facultatif pour les files /queue)
uv run arq esms_worker.tasks.WorkerSettings

# Terminal 3 : Frontend Web
cd apps/web && npm install && npm run dev
```

### 2. Installation Manuelle Légère avec SQLite (Linux / macOS / Windows)

```bash
python -m venv .venv
# Linux / macOS : source .venv/bin/activate
# Windows :       .\.venv\Scripts\Activate.ps1

pip install -e packages/esms_engine -e packages/esms_importers -e apps/api -e apps/worker

# Linux / macOS :
export APP_ENV=development
export DATABASE_URL="sqlite+aiosqlite:///$(pwd)/esms_dev.db"
uvicorn esms_api.main:app --reload --port 8000
```

Dans un autre terminal :

```bash
cd apps/web
npm install
npm run dev
```

### 3. Déploiement en Production

Configurez `.env` avec de véritables identifiants (`APP_ENV=production` exige une clé `APP_SECRET_KEY` robuste) :

```env
APP_ENV=production
APP_SECRET_KEY=remplacez-cette-cle-par-un-secret-aleatoire-de-64-caracteres
DATABASE_URL=postgresql+asyncpg://utilisateur:motdepasse@hote:5432/esms_modern
REDIS_URL=redis://hote:6379/0
CORS_ORIGINS=https://votre-domaine.com
```

Appliquez les migrations et compilez le frontend statique :

```bash
cd apps/api && uv run alembic upgrade head
cd ../web && npm ci && npm run build
```

Servez `apps/web/dist` via Nginx/Caddy (avec redirection SPA vers `index.html`) et relayez `/api` et `/ws` vers `uvicorn esms_api.main:app --host 0.0.0.0 --port 8000`.

---

## 🏗️ Structure du Projet

```plaintext
esms-modern/
├── apps/
│   ├── api/                  # FastAPI, ORM SQLAlchemy Async, Alembic, JWT/Argon2 et services
│   ├── web/                  # Portail React 18 + TypeScript + Vite
│   └── worker/               # Worker asynchrone ARQ sur Redis
├── packages/
│   ├── esms_engine/          # Moteur déterministe pur (12/6 postes, AST, VAR, xG, narrateur)
│   └── esms_importers/       # Importateur/exportateur compatible ESMS classique (.txt / .dat)
├── docs/screenshots/         # Captures d'écran du portail web
├── start-local.bat           # Lanceur 1-clic pour Windows
├── start-local.ps1           # Script d'installation automatique et démarrage local
├── docker-compose.yml        # PostgreSQL 16 + Redis 7
└── pyproject.toml            # Configuration du workspace Python
```

### Endpoints Principaux de l'API (`/docs`)

| Groupe | Routes Clés |
| :--- | :--- |
| **Auth et Setup** | `GET /api/auth/setup-status`, `GET/POST /api/auth/setup-admin`, `POST /api/auth/login`, `POST /api/auth/refresh` |
| **Compétitions** | `GET/POST /api/leagues`, `GET /api/leagues/{id}/overview`, `POST .../schedule`, `POST .../advance-stage`, `GET/PUT .../settings` |
| **Équipes** | `GET /api/teams`, `GET/PATCH /api/teams/{id}`, `GET /api/teams/{id}/export-txt`, `POST /api/admin/teams/transfermarkt-preview` |
| **Compositions** | `GET/PUT /api/matches/{id}/lineup/{tid}`, `POST /api/competitions/{cid}/rounds/{r}/lineups/check` |
| **Matchs et Live** | `POST /api/matches/{id}/simulate-sync`, `GET /api/matches/{id}`, `GET .../export-report-txt`, `GET .../verify-integrity`, `WS /ws/matches/{id}` |
| **Import** | `POST /api/imports/dry-run`, `POST /api/imports/commit-roster` |

---

## 🧪 Tests et Qualité de Code

```bash
# Lint Python (Ruff)
uv run ruff check packages apps

# Tests Python (engine, importers, API et worker)
uv run pytest -v

# Tests Frontend (Vitest + Testing Library)
npm --prefix apps/web test

# Build de production (TypeScript + Vite)
npm --prefix apps/web run build
```

---

## 🔐 Sécurité Intégrée

- **Aucun compte par défaut** : la première visite active `/setup-admin` et verrouille définitivement le formulaire en `404` après l'enregistrement du premier `ADMIN`.

- **Argon2 + JWT** : mots de passe hachés avec Argon2 et sessions gérées par *access/refresh tokens*.

- **RBAC et Secret d'Avant-Match** : les managers ne modifient que leur propre club et ne peuvent jamais consulter les compositions adverses avant le match.

- **Anti-Re-Simulation** : sceau cryptographique **HMAC-SHA256** par match et chaîne vérifiable sur l'ensemble de la compétition.

---

## 📃 Licence

Ce projet est distribué sous la licence [MIT](LICENSE).
