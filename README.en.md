# ⚽ ESMS Modern – Tactical Football Simulator & Competition Portal

[![Español](docs/badges/lang-es.svg)](README.md)
[![English](docs/badges/lang-en.svg)](README.en.md)
[![Français](docs/badges/lang-fr.svg)](README.fr.md)

[![Release](https://img.shields.io/github/v/release/ddomene/esms-modern?color=10b981&label=Release&style=flat-square)](https://github.com/ddomene/esms-modern/releases/latest)
![CI](https://github.com/ddomene/esms-modern/actions/workflows/ci.yml/badge.svg?branch=master)
![License](https://img.shields.io/badge/License-MIT-blue?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white&style=flat-square)
![FastAPI](https://img.shields.io/badge/FastAPI-Async-009688?logo=fastapi&logoColor=white&style=flat-square)
![React](https://img.shields.io/badge/React%20%2B%20TypeScript-Vite-61DAFB?logo=react&logoColor=0b1320&style=flat-square)
![Database](https://img.shields.io/badge/DB-SQLite%20%7C%20PostgreSQL%2016-336791?logo=postgresql&logoColor=white&style=flat-square)
![Integrity](https://img.shields.io/badge/Anti--Fraud-HMAC--SHA256-f59e0b?style=flat-square)

**ESMS Modern** is a full-featured tactical football simulation and competition management platform (leagues, cups, group stages, and playoffs). It combines a **deterministic Python engine**, a **FastAPI REST/WebSocket API**, and a **modern React + TypeScript web portal**, while maintaining bidirectional compatibility with classic ESMS `.txt` and `*sht.txt` files.

![ESMS Modern Official Competition Portal](docs/screenshots/02-competition-hub.png)

---

## 🗺️ Roadmap (Upcoming Releases)

This is the planned roadmap for the evolution of **ESMS Modern** following the first stable release (`v1.0`):

| Version | Main Focus | Status |
| :--- | :--- | :--- |
| **v1.0** | Dual engine (12/6 pos.), Broadcast Web Portal, Editorial Match Report, SHA-256 Seal, Transfermarkt & Admin Suite | ![Released](https://img.shields.io/badge/Released-10b981?style=flat-square) |
| **v1.1** | Transfer market, club budgets, and automated Discord / Telegram webhooks | ![Next Release](https://img.shields.io/badge/Next%20Release-0ea5e9?style=flat-square) |
| **v1.2** | Multi-season archive, trophy cabinets, all-time records, and PNG graphic cards for forums | ![Planned](https://img.shields.io/badge/Planned-f59e0b?style=flat-square) |
| **v1.3** | 2D tactical viewer in Match Center, `xG` shot map, and live matchday simulcast | ![Planned](https://img.shields.io/badge/Planned-f59e0b?style=flat-square) |
| **v2.0** | Youth academy & reserve teams, national teams, full multi-language support, and all-in-one Docker image | ![Future](https://img.shields.io/badge/Future-64748b?style=flat-square) |

### Planned upcoming improvements

- 💼 **v1.1 — Transfer Market, Club Finances & Notifications**: transfers, loans, and player swaps between managers with administrator approval; club financial management (budgets, standings prize money, and stadium gate receipts); and **Discord / Telegram Webhooks** to automatically post match results, chronicles, and lineup deadline alerts.

- 📚 **v1.2 — Multi-Season Archive, Trophy Cabinets & Forum Graphics**: browsable archive of past seasons, club trophy cabinets, all-time top scorers / assist leaders / MVP records, skill evolution charts after each `Rerater`, and PNG exports of the *Team of the Matchday* and scoreboards.

- 📡 **v1.3 — 2D Matchday Viewer & Live Simulcast**: live 2D pitch view synchronized with the Match Center WebSocket, visual `xG` shot map by pitch zone, and a *Multicast* view to follow every fixture of a matchday live at the same time.

- 🌐 **v2.0 — Youth Academy, National Teams & All-in-One Infrastructure**: youth academy prospects and linked reserve/B teams, international call-ups for national team tournaments, complete UI and narrator translation into multiple languages, and one-click deployment with a unified Docker container (API + Web + PostgreSQL + Redis).

---

## 🎯 Starting Point

**ESMS Modern** builds on the legacy of **ESMS (*Electronic Soccer Management Simulator*)**, the classic plain-text football simulator that has powered hundreds of online leagues and forum communities for over twenty years. In the classic ecosystem, every competition revolved around C command-line binaries (`esms`, `updtr`, `rerater`) and fixed-column text files: `.txt` rosters, `*sht.txt` teamsheets, tactical matrices (`tactics.dat`), league rules (`league.dat`), and commentary templates (`language.dat`).

That approach had strengths well worth preserving at all costs—lightweight, transparent, deterministic, and portable via `.txt` files—but it also carried major friction when running modern leagues:

- **Manual management with no visual interface**: building lineups by editing plain text by hand, collecting each manager's sheet via email or forum, and manually checking suspended players, injuries, or illegal formations led to frequent errors before every matchday. **ESMS Modern** replaces that workflow with a complete web portal featuring role-based access control (`ADMIN`, `MANAGER`, and `VIEWER`), automated validation, and opponent lineup secrecy until kickoff.

- **Outdated positional system**: traditional ESMS relied on a reduced 6-position layout with rigid side dependencies and no separate speed attribute. Here we introduce a **12-position sideless Modern Mode** (`GK, LI, DF, LD, DM, MI, MF, MD, EI, AM, ED, FW`) together with a dedicated **Speed (`Vel`)** attribute—without forcing classic communities to migrate: every competition can also be configured in **Legacy FIFA Mode** (6 positions and exact 27 columns).

- **Outdated rules and tactical realism**: the original engine did not support modern professional football rules (5 substitutions in 3 windows + halftime, extra time with an additional substitution, VAR interventions, or modern analytics). The new engine integrates all of these mechanics alongside `xG`, `xA`, individual `1.0–10.0` match ratings, lane-based attack breakdowns, and progressive fatigue tied to stamina (`Sm`).

- **Limited and fragile conditional orders**: hand-writing conditionals in `*sht.txt` was unintuitive and highly prone to syntax errors. **ESMS Modern** introduces a **full AST parser** supporting compound expressions (`ONCE`, `AND`, `OR`, `NOT`, parentheses) backed by a visual builder on the tactics board that still outputs `*sht.txt`-compatible code.

- **Mechanical match logs and the historic trust problem**: classic reports repeated very short lines, and because matches were run on the administrator's PC, there was always lingering doubt about whether a match had been re-simulated until a favorable score appeared. To solve both issues, the system combines a far richer journalistic **Editorial Match Report** with a chained **HMAC-SHA256 Cryptographic Seal** that blocks re-simulations and lets anyone audit any result.

- **Fragmented tools across the season cycle**: previously, admins had to chain external utilities to build schedules, run cups, execute `updtr`, track injuries, or run `rerater` between seasons. Now the entire sporting lifecycle lives inside a single platform with ACID transactional persistence and direct import from **Transfermarkt** or `.txt` files.

| Area | Classic ESMS (C Console) | ESMS Modern |
| :--- | :--- | :--- |
| **Interface** | CLI binaries and manual text editing | Full Web Portal with roles (`ADMIN`, `MANAGER`, `VIEWER`) |
| **Positional system** | 6 classic positions with sides | **Modern Mode (12 sideless positions)** & **Legacy FIFA Mode (6 pos. · 27 cols)** |
| **Attributes & rules** | No speed, 3 subs, no VAR | **Speed (`Vel`)** attribute, **5 subs in 3 windows**, extra time, penalties & **VAR** |
| **Tactical orders** | Basic flat syntax | **Full AST Parser** (`ONCE`, `AND`, `OR`, `NOT`, parentheses) + visual builder |
| **Match report** | Repetitive short lines | **Journalistic Editorial Report** (6 sections + 15' momentum) + **`.txt` report** |
| **Anti-fraud** | Manual trust | Chained **HMAC-SHA256 Cryptographic Seal** + re-simulation lock |
| **Clubs & tournaments** | Manual external schedules | Leagues, Cups, Groups + Champions-style Brackets & **Transfermarkt import** |

---

## 🧩 Included Modules

| Module | Description |
| :--- | :--- |
| 🏆 **Competition** | ![Competition](https://img.shields.io/badge/Standings%2C%20zones%2C%20form%2C%20groups%2C%20brackets%20and%20matchdays-10b981?style=flat-square) |
| 📺 **Match Center** | ![Match Center](https://img.shields.io/badge/TV%20Scorebug%2C%20Editorial%20Report%2C%20WebSocket%20Replay%20and%20SHA--256%20Seal-0ea5e9?style=flat-square) |
| 📋 **Tactics Board (12 Pos.)** | ![Tactics Board](https://img.shields.io/badge/Drag--and--Drop%20pitch%2C%20presets%20and%20visual%20AST%20orders%20builder-10b981?style=flat-square) |
| 👥 **Squad (.txt)** | ![Squad](https://img.shields.io/badge/Sortable%20stats%20and%20strict%2031%20%2F%2027--column%20export-64748b?style=flat-square) |
| 🔐 **Initial Setup (`/setup-admin`)** | ![Setup Admin](https://img.shields.io/badge/One--time%20first%20Admin%20creation%20and%20permanent%20404%20lock-ef4444?style=flat-square) |
| 🌍 **Admin · Competitions** | ![Admin Competitions](https://img.shields.io/badge/Leagues%2C%20Cups%2C%20Champions%2C%20Playoffs%2C%20templates%20and%20Transfermarkt-f59e0b?style=flat-square) |
| 🛡️ **Admin · Teams** | ![Admin Teams](https://img.shields.io/badge/Create%20via%20.txt%20or%20Transfermarkt%2C%20crests%2C%20stadiums%20and%20managers-f59e0b?style=flat-square) |
| 📂 **Lineup Validator** | ![Lineup Validator](https://img.shields.io/badge/Matchday%20folder%20check%2C%20Auto--Fix%20errors%20and%20442T-0ea5e9?style=flat-square) |
| 📥 **Import ESMS** | ![Import ESMS](https://img.shields.io/badge/Classic%20.txt%20%2F%20.dat%20import%20with%20dry--run%20diagnostics-64748b?style=flat-square) |
| ⚙️ **Settings** | ![Settings](https://img.shields.io/badge/Modern%20%2F%20Legacy%20mode%2C%20tactical%20matrix%2C%20home%20advantage%20and%20rules-64748b?style=flat-square) |
| ⚡ **updtr · Between Matchdays** | ![updtr](https://img.shields.io/badge/Smart%20fitness%20recovery%20League%20%2B%20Cup%20and%20suspensions-10b981?style=flat-square) |
| 🏥 **Infirmary** | ![Infirmary](https://img.shields.io/badge/Centralized%20injury%20management%20and%20matchday%20reductions-ef4444?style=flat-square) |
| 📈 **Rerater & Season** | ![Rerater](https://img.shields.io/badge/Age%20and%20position%20progression%20with%20season%20closing-f59e0b?style=flat-square) |

### Module breakdown

- 🏆 **Competition**: central hub for following every tournament. Displays the competition *Hero* banner with a season progress bar and current leader, the standings table with promotion/playoff/relegation zones and form pips (`W`/`D`/`L`), group tables and knockout brackets where applicable, plus a browsable fixture list split by *First Half*, *Second Half*, and *Knockouts* with PNG schedule export and per-matchday ZIP package downloads.

- 📺 **Match Center**: analysis and broadcast center for every match. Brings together the TV *Scorebug*, 12 comparative stat bars, official head-to-head ESMS lineups, live-auditable anti-fraud cryptographic certificate, **Editorial Match Report** with 15-minute attacking momentum blocks, full *box score*, `.txt` report download, and **Live WebSocket Replay** with speed and pause controls.

- 📋 **Tactics Board (12 Pos.)**: interactive tactical environment so managers and admins can build lineups without editing text manually. Drag and drop players onto the 12-position sideless pitch (or 6 positions in Legacy Mode), apply formation presets (`4-3-3`, `4-2-3-1`, `4-4-2`, `3-5-2`), set base tactic, aggression (`AGG 1–20`), penalty taker (`PK`), manage regulation substitutes, and visually compose AST conditional orders or paste/download `*sht.txt` files.

- 👥 **Squad (.txt)**: official dressing-room sheet for each club. Includes summary metrics (total squad size, average age, average fitness, top scorer, and player availability), a full table sortable by positional hierarchy (`GK → FW`) or any attribute/stat, quick short-name (`abbr`) editing for admins, inline preview, and strict export to 31-column (Modern) or 27-column (Legacy) `.txt` format.

- 🔐 **Initial Setup (`/setup-admin`)**: first-boot security gatekeeper. When the database has no `ADMIN` account yet, every visit automatically redirects to the primary administrator registration form; as soon as that account is created, both the web route and the `GET`/`POST /api/auth/setup-admin` endpoints lock permanently, returning **HTTP 404 Not Found**.

- 🌍 **Admin · Competitions**: tournament design and governance center. Create leagues (single/double round-robin), single/two-legged knockout cups, and hybrid Group Stage + Knockout tournaments (including Champions League format), configure table zones and stepped playoffs, save reusable templates, generate automatic or manual schedules, advance stages, execute promotions/relegations, and import entire divisions from Transfermarkt.

- 🛡️ **Admin · Teams**: platform-wide club manager. Filter clubs by competition, create teams by uploading classic `.txt` rosters or importing from Transfermarkt, fetch club crests automatically, edit short name (`abbr`), stadium, and assigned manager, and monitor squad sizes.

- 📂 **Lineup Validator**: built right into each matchday bar for admins handling local `*sht.txt` sheets. Open the matchday folder directly in the OS, validate all teams at once categorized into `OK`, `Errors`, or `KO` (no-show), inspect every specific rule violation, automatically repair errors with **Auto-Fix**, and generate the regulation `442T` default lineup for `KO` clubs.

- 📥 **Import ESMS**: anti-corruption layer designed to migrate historic leagues safely. Upload classic rosters (`25/27/31` columns), `*sht.txt` sheets, `tactics.dat`, and `league.dat`, running a **`dry-run`** diagnostic first to detect format, warnings, and mappings before committing to the database.

- ⚙️ **Settings**: fine-grained simulator control panel per competition. Configure engine mode (`MODERN` or `LEGACY`), minimum and maximum substitute limits, extra time and penalties, home-field advantage, the full tactical bonus matrix, and `Rerater` cadence and age/position bracket rules.

- ⚡ **updtr · Between Matchdays**: replaces the classic `updtr` binary with a centralized dashboard that detects which clubs played League, Cup, or rested in the current window, applies `FULL` or standard fitness recovery accordingly, decrements suspensions, and records per-club traceability (`+Fit`).

- 🏥 **Infirmary**: unified medical panel across the platform to monitor injured players (`Inj > 0`), enforce configurable minimum recovery durations, and apply injury matchday reductions or medical clearances cleanly between rounds.

- 📈 **Rerater & Season**: automates cycle and season closures. Executes skill progressions and regressions by age and position brackets with anti-duplicate locking so the same period cannot be executed twice, and handles player aging and a clean transition into the new season.

---

## ✨ Key Highlights

### 1. Dual Deterministic Simulation Engine (`Modern` & `Legacy FIFA`)

At the core of `packages/esms_engine` is a pure-Python engine decoupled from both web and database layers, completely deterministic from its seed (`seed`):

- **Two selectable ruleset modes per competition**:

  - **Modern Mode**: 12 sideless positions (`GK`, `LI`, `DF`, `LD`, `DM`, `MI`, `MF`, `MD`, `EI`, `AM`, `ED`, `FW`), the `Vel` attribute (dribbling pace, recovery runs, and wing duels), strict **31-column `.txt`** export, and the FIFA rule of **5 substitutions in 3 windows** plus halftime and an extra sub in extra time.

  - **Legacy FIFA Mode**: direct compatibility with classic **6-position**, **27-column `.txt`** communities and benches of up to **12 substitutes**.

- **Authentic match dynamics**: territorial battle across the three lanes (*Left Wing*, *Central Channel*, *Right Wing*), tactical matchup matrix and aggression (`AGG 1–20`) weighting, progressive fatigue driven by `Sm` affecting in-match performance and ending `Fit`, `+2 / +10 DP` disciplinary system with suspension accumulation (`SUS`), rebounds, second balls, goalkeeper rushes, injuries, and bench reactions.

- **Typed VAR and advanced analytics**: genuine VAR reviews (disallowed goal, penalty awarded or overturned, straight red card review), expected goals (`xG`) and expected assists (`xA`), individual `1.0–10.0` ratings, and automatic **MVP (`MoM`)** selection.

### 2. Conditional Orders AST Parser & Tactical Secrecy

Bench instructions are no longer fragile raw strings—they are compiled into an **Abstract Syntax Tree (AST)**:

- Supports `TACTIC`, `SUB`, `CHANGEPOS`, `CHANGEAGG`, and `CHANGEPK` actions combined with the `ONCE` modifier (single execution) and full boolean logic (`AND`, `OR`, `NOT`, and parentheses).

- Supports rich predicates including minute (`MIN`), score difference (`SCORE`), fatigue (`FITNESS`), own or opponent red cards (`TEAM_RED`, `OPP_RED`), stoppage time (`ADDED_TIME`), match phase (`PHASE`), and penalty taker (`PK_TAKER`).

- Includes a step-by-step visual builder on the tactics board, classic `*sht.txt` paste/download compatibility, and API-enforced **pre-match secrecy** so no rival manager can peek at submitted tactics before kickoff.

### 3. Journalistic Editorial Report & Official `.txt` Match Report

`match_report_service.py` together with `narrator.py` elevates every match presentation in two simultaneous formats:

- **Web Portal Editorial Chronicle**: crafts a context-aware headline (aware of comebacks, early openers, stoppage-time winners, extra time, braces, hat-tricks, and impact substitutes), narrative tags, tactical match preview with referee profile, **6 journalistic prose sections** (*Verdict & Overall Pulse*, *Match Story*, *Tactical Duel & Analysis*, *Standout Performers*, *Refereeing, Discipline & Benches*, and *Goalscorers Summary*), plus a **15-Minute Attacking Momentum** bar.

- **Classic ESMS `.txt` Report**: preserves the iconic side-by-side lineups and minute-by-minute structure ready to post on forums, now upgraded with a *Match Preview*, halftime and full-time tactical recaps, an ASCII *Pulse* momentum column, and *The Chronicler's Analysis* section.

### 4. Anti-Fraud Cryptographic Seal (ESMS Security Seal)

Built to protect competitive integrity in every online league:

- Every simulated match receives a unique **HMAC-SHA256** seal chained to the previous match in the same competition (*Hash Chain*), along with cryptographic fingerprints of the pre-match rosters/lineups and the final score/chronicle.

- The backend blocks re-simulations of already-played matches and tracks any blocked attempts.

- Any user can click **Live Seal Audit** in the Match Center or paste an exported `.txt` file to verify that the report matches the official simulation bit-for-bit and has never been tampered with.

### 5. Complete Competition Engine, Brackets & Transfermarkt Import

- **Out-of-the-box formats**: single or double round-robin Leagues (balanced Berger scheduling), single- or two-legged Knockout Cups (with extra time and penalties), **Group Stage + Knockout** tournaments (including the *Champions League* single 32-team league phase format: 8 matchdays, Top 8 straight to Round of 16 + 16 teams to the knockout play-off round), and **Stepped Playoffs** (with configurable direct promotion, 1st-round BYE, play-in, relegation playoff, and direct relegation zones).

- **Flexible management**: automatic schedule generation or manual matchday-by-matchday scheduling, **reusable tournament templates**, forum-ready **PNG schedule export**, and full-matchday **ZIP downloads** (reports + updated rosters).

- **Transfermarkt bridge & classic files**: parses entire divisions or individual clubs from Transfermarkt URLs (fetching crests, stadiums, managers, and squads with calibrated ratings), alongside classic `dry-run` imports (`25/27/31` cols, `*sht.txt`, `.dat`) and a **Lineup Folder Validator** that inspects local sheets (`OK` / `Errors` / `KO`), repairs mistakes automatically (`Auto-Fix`), and generates regulation `442T` lineups for no-show clubs.

### 6. Full Season Lifecycle & Clean Boot (`/setup-admin` + `404`)

- **Integrated tools between matchdays and seasons**:

  - **Centralized `updtr`**: applies smart fitness recovery distinguishing clubs competing on two fronts (League + Cup) from resting clubs, leaving full `+Fit` traceability.

  - **Infirmary**: dedicated panel to oversee injured players, decrement injury matchdays with configurable rules, and handle medical clearances.

  - **`Rerater` & Season Closing**: configurable progressions and regressions by position and age with anti-duplicate cycle locking and a clean transition to the next campaign.

- **Zero-trust security from minute one**: the project ships completely blank, with no demo leagues or default accounts. On first visit, the portal detects that no administrator exists and redirects to `/setup-admin`; once the primary account is created, both the web route and `/api/auth/setup-admin` permanently return **HTTP 404**.

---

## 🖼️ Web Portal Walkthrough

### 🔐 1. Secure First Boot (`/setup-admin`) & 404 Lock

When starting with an empty database, the portal detects that no administrator exists and automatically redirects to `/setup-admin`. Once the primary account is created, both the web route and `GET`/`POST /api/auth/setup-admin` permanently return **HTTP 404 Not Found**.

![Initial Administrator Setup Form](docs/screenshots/01-setup-admin.png)

---

### 🏆 2. Competition Portal (`Competition`)

- **Hero** banner with season progress bar and current leader card.

- Interactive standings table with club crests, configurable promotion/playoff/relegation zones, color-coded goal difference, and form pips (`W` / `D` / `L`).

- Round navigation (*First Half*, *Second Half*, *Knockouts*), matchday-by-matchday selector, **PNG fixture schedule** download, **matchday ZIP package**, and lineup folder validator.

![Competition Portal and Matchdays](docs/screenshots/02-competition-hub.png)

---

### 📺 3. Match Center, SHA-256 Seal & Editorial Chronicle (`Match Center`)

- **Broadcast Scorebug** with 12 comparative stat bars, official side-by-side ESMS lineups, and substitution log.

- **Cryptographic Uniqueness Certificate** with live auditing and `.txt` report verifier.

- **Editorial Match Chronicle** with preview, 6 analytical blocks, 15-minute momentum breakdown, full *box score*, and **Live WebSocket Replay** (`1x`, `2x`, `5x`, or instant).

![Match Center with Broadcast Scorebug, SHA-256 Seal and Editorial Chronicle](docs/screenshots/03-match-center-chronicle.png)

---

### 📄 Anatomy of the Official `.txt` Report — Improvements Over Classic ESMS

Alongside the interactive Match Center view, every match still generates its downloadable **`.txt` file** ready to post in community forums. Below are **actual excerpts generated by the engine** *(generated in Spanish in `v1.0`; full multi-language narrator support is planned for `v2.0`)* highlighting the upgrades over the classic report:

#### 1. 12-Position Lineups Sheet & Match Preview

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

**What's improved over classic ESMS:** it preserves the iconic side-by-side starting XI layout (`GK | GK`, `SUB | SUB`) so any veteran feels right at home, while adding the auto-detected formation (`4-1-3-2 N`), the **12 sideless positions** (`LI`, `LD`, `DM`, `MI`, `MD`, `EI`), stadium/manager/referee metadata, and an **Editorial Preview** setting up the tactical matchup and refereeing style before minute 1.

#### 2. ESMS+ Minute-by-Minute Commentary, Chained Plays & Halftime Analysis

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

**What's improved over classic ESMS:** compared to the isolated 2-line actions of old ESMS, plays here **chain together with realistic continuity** (shot off the crossbar → loose ball → point-blank rebound; foul → `(REF)` advantage played → cross into the box; blocked shot → corner → towering header), the real reason behind **stoppage time** is detailed, **contextual goal callouts** are added (braces, comebacks, late winners, impact subs), and **halftime and full-time tactical readings** reflect the real flow of the match.

#### 3. Extended Box Score (`Vel`, `Sot`, `ABs`, `Fit`, `Rat`) & 15-Minute Attacking Momentum with ASCII Pulse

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

**What's improved over classic ESMS:** the *box score* shows at a glance the new attributes (`Sm`, `Vel`), shots on target (`Sot`), exact ability points gained or lost during the match (`KAb`, `TAb`, `PAb`, `SAb`), ending fitness (`Fit`), and `1.0–10.0` match rating (`Rat`). It also adds a **15-Minute Attacking Momentum** table with ASCII `Pulse` bars so you can read in plain text how control shifted throughout the match (for instance, the away siege in `76-90'+` after the home red card in minute `70'`).

#### 4. The Chronicler's Analysis & Anti-Fraud Cryptographic Certificate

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

**What's improved over classic ESMS:** the `.txt` file closes with a **complete journalistic match chronicle** ready to copy and paste directly into the community forum (dynamic headline, key tags, and 6 prose sections aligned with the real events), followed by the **`ESMS SECURITY SEAL` Cryptographic Certificate** containing the HMAC-SHA256 seal, competition chain link, and SHA-256 hashes of the lineups and score so any manager can verify that the match was simulated once and never altered.

---

### 📋 4. Interactive Tactics Board (`Tactics Board (12 Pos.)`)

- Visual **Drag-and-Drop** pitch covering the 12 sideless positions with tactical presets (`4-3-3`, `4-2-3-1`, `4-4-2`, `3-5-2`), *Auto XI*, aggression (`AGG 1–20`), penalty taker (`PK`), and regulation bench (`5–12` substitutes).

- **Visual conditional orders builder (AST DSL)** and direct `*sht.txt` import/export.

- Pre-match secrecy: submitted lineups remain hidden from rivals until simulation.

![Interactive 12-Position Tactics Board](docs/screenshots/04-tactics-board.png)

---

### 👥 5. Squad & `.txt` Export (`Squad (.txt)`)

- Dressing-room header with club metrics (*Active Squad*, *Average Age*, *Fitness*, *Top Scorer*, and *Availability*).

- Table sortable by positional hierarchy (`GK → FW`) or any individual stat, with inline preview and direct export in 31- or 27-column `.txt` format.

![Club Squad and .txt Export](docs/screenshots/05-squad-roster.png)

---

### ⚙️ 6. Administration Suite (`Management · ADMIN Only`)

Logging in as `ADMIN` reveals the **`MANAGEMENT`** block in the navigation bar with the 7 administrative panels needed to run anything from a single league among friends to a full pyramid of divisions, domestic cups, and continental competitions.

![Competitions Administration and Transfermarkt Panel](docs/screenshots/06-admin-competitions.png)

#### How to create a League (Divisions, Legs, Zones & Playoffs)

In **Admin · Competitions**, choose **Regular League / Division** and configure step by step:

1. **Identity & ESMS engine**: set the division name (e.g. *Premier Division*), an optional `slug`, and pick the engine format: **Modern Mode** (`12` positions · `31` columns) or **Legacy FIFA Mode** (`6` positions · `27` columns · up to `12` substitutes).

2. **Rounds & schedule format**: choose **Single Round-Robin** (`LEAGUE_SINGLE`), **Double Round-Robin** (`LEAGUE_DOUBLE`, generated with the balanced Berger algorithm alternating home/away), or a **Custom number of matchdays**. You can also decide whether the schedule is generated automatically upon creation or in **Manual matchday-by-matchday** mode to pair each round yourself right from the dashboard.

3. **Standings Zones & Stepped Playoffs**: configure how many spots correspond to **Direct Promotion**, **Playoff with 1st-Round BYE**, **Playoff playing 1st Round**, **Relegation Playoff**, and **Direct Relegation** (includes a quick *Stepped Playoff* preset: `2 direct · 3rd–4th BYE · 5th–8th`). The standings table automatically color-codes every zone and builds the preset playoff bracket when applicable.

4. **Participants & promotions/relegations**: select participating clubs (you can filter clubs from other competitions or create new teams later). Once the league concludes, dedicated controls let you execute **promotions and relegations** cleanly across regular divisions without mixing cups.

#### How to create Cups, Group Stage + Knockout Tournaments (Champions) & Templates

In **Admin · Competitions**, choose **Cup / Tournament** to design custom competitions:

1. **Direct Knockout (`KNOCKOUT_SINGLE` / `KNOCKOUT_DOUBLE`)**: set the number of participants and configure each knockout round (Round of 16, Quarter-finals, Semi-finals, and Final), individually choosing which rounds are **Two-Legged** and which are **Single-Leg** (for instance, two-legged knockouts and a single-leg Final with extra time and penalties).

2. **Group Stage + Knockouts (`GROUPS_THEN_KNOCKOUT`)**:

   - Supports both **classic multi-group stages** (e.g. 4 groups of 4 teams) and **Champions League-style Single League Phase** (e.g. 32 teams, 8 matchdays in a single table, Top 8 straight to the Round of 16 + 16 clubs to the Knockout Play-off Round).

   - Configure group size, group schedule (single round, double round, or custom matchdays), number of direct qualifiers and play-off qualifiers per group, and fixed bracket paths or random draw.

   - Automatically generates the **Preset Bracket** where each tie shows its qualification slots, and once a stage finishes, clicking **Advance to Next Stage / Knockout Round** resolves qualifiers and creates the next round's fixtures.

3. **Reusable tournament templates**: check *Save this format as a reusable template* when creating any league or cup (e.g. *Domestic Cup Format* or *Champions 32*) to reuse or tweak that structure in future seasons in one click.

4. **Manual rounds & schedule control**: if you prefer live draws or bespoke schedules, enable **Manual matchday-by-matchday / round-by-round** and use `+ Schedule Manual Matchday / Round` on the dashboard to pair available teams (single-leg or two-legged), or clear and regenerate the full calendar whenever you still need to adjust participants.

![Cup Builder, Group Stage and Preset Knockout Bracket](docs/screenshots/07-admin-cup-groups.png)

#### How to import Full Leagues & Clubs from Transfermarkt

ESMS Modern integrates a real two-level **Transfermarkt** importer to populate your competitions with realistic squads in minutes:

- **Import a full division from Transfermarkt (in `Admin · Competitions`)**:

  1. Paste the official Transfermarkt competition URL in the bottom field (for example: `https://www.transfermarkt.es/laliga/startseite/wettbewerb/ES1`).

  2. Click **Analyze Transfermarkt Division**: the backend fetches the clubs in the division and displays an interactive table with each team, its crest, and a suggested abbreviation (`abbr`).

  3. Check or uncheck the clubs you want to import and edit any abbreviation (`abbr`) before confirming.

  4. Click **Create New League**: the system creates the competition, automatically imports the selected clubs' rosters (mapping Transfermarkt positions to the ESMS `GK..FW` system and calibrating `St/Tk/Ps/Sh/Sm/Vel/Ag` ratings from player profiles and market value), populates crests/stadiums, and generates the fixture list if selected.

- **Import individual clubs from Transfermarkt or `.txt` (in `Admin · Teams`)**:

  1. Paste a specific Transfermarkt club URL and click **Preview Club**: you will see the complete player list with age, nationality, ESMS-mapped position, market value, and suggested ratings, along with the automatically detected **stadium** and **crest**.

  2. Adjust the abbreviation (`abbr`), target league, or club details and confirm; the club is immediately ready to play, and you can export its roster as `.txt` (31 or 27 columns) anytime from **Squad (.txt)**.

  3. If you already have clubs from a previous ESMS community, you can also register them by uploading their classic **`.txt` file** directly (with duplicate detection and automatic conversion), or use the **Crest** button in the teams table to search and assign the official Transfermarkt crest to any existing club.

![Global Team Management, Promotions/Relegations and Transfermarkt or .txt Import](docs/screenshots/08-admin-teams-transfermarkt.png)

#### Matchday Operations & Season Maintenance

- **Per-matchday lineup folder control**: from each matchday card, the admin has **Open Folder**, **Check Lineups** (classifying each club into `OK`, `Errors`, or `KO` with exact error messages, plus a **Fix** button for automatic repair and **Generate 442T** for no-show clubs), and **Simulate Matchday X** to batch-simulate all pending fixtures.

- **Advanced simulator settings (`Settings`)**: switch between presets (*Modern ESMS*, *Legacy FIFA*, *Classic ESMS 1999*), tune home advantage, substitutions, VAR/discipline rules, `ABs` progression, tactical matrix, and `league.dat` import/export.

![Simulator Settings — Presets, Engine, VAR and Tactical Matrix](docs/screenshots/09-admin-settings-tactics.png)

- **Between-matchday recovery (`updtr`), Infirmary & `Rerater`**: applies fitness recovery differentiating clubs with recent matches from resting clubs, monitors tired, injured (`inj.`), and suspended (`sus.`) players, downloads squad packs as ZIP, and runs cycle or season rollovers in **Rerater & Season**.

![Centralized updtr Dashboard — Between-Matchday Fitness Recovery and Squad Control](docs/screenshots/10-admin-updtr-recovery.png)

---

## 🔧 Prerequisites

1. 🐍 **Python 3.11 or higher** ([python.org](https://www.python.org/downloads/) — check *"Add Python to PATH"* on Windows).

2. 🟢 **Node.js 20 LTS or higher** ([nodejs.org](https://nodejs.org/)).

3. 🐳 **Docker Desktop** *(optional, only if you want to run PostgreSQL 16 + Redis 7 instead of local SQLite)*.

---

## 🚀 Local Quick Start (1-Click on Windows)

Designed so you only need Python and Node.js installed to launch everything:

1. Clone or download the repository.

2. Double-click **`start-local.bat`** (or run `.\start-local.ps1` in PowerShell).

```powershell
git clone https://github.com/ddomene/esms-modern.git
cd esms-modern
.\start-local.ps1
```

The script automates the entire process:

- Detects system Python and creates `.venv` automatically *(no `uv` required)*.

- Checks every required Python package one by one and **automatically installs any missing ones**.

- Installs `node_modules` inside `apps/web` if not already present.

- Starts the FastAPI backend at `http://127.0.0.1:8000` (automatically creating empty tables in `esms_dev.db`).

- Starts the web portal at `http://localhost:5173` and opens `/setup-admin` to register your administrator account.

Available optional parameters:

```powershell
.\start-local.ps1 -ApiPort 8000 -WebPort 5173   # Change ports
.\start-local.ps1 -ForceRestart                 # Restart previous processes on those ports
.\start-local.ps1 -NoBrowser                    # Do not open the browser automatically
.\start-local.ps1 -SeedDemo                     # Optional: seed a test demo league
```

---

## 🛠️ Alternative Installations

### 1. Full Stack with Docker Compose (PostgreSQL 16 + Redis 7 + ARQ Worker)

```bash
cp .env.example .env
docker compose up -d
uv sync --dev
cd apps/api && uv run alembic upgrade head && cd ../..

# Terminal 1: FastAPI API
uv run uvicorn esms_api.main:app --reload --port 8000

# Terminal 2: ARQ Worker (optional for /queue background jobs)
uv run arq esms_worker.tasks.WorkerSettings

# Terminal 3: Web Frontend
cd apps/web && npm install && npm run dev
```

### 2. Lightweight Manual Setup with SQLite (Linux / macOS / Windows)

```bash
python -m venv .venv
# Linux / macOS: source .venv/bin/activate
# Windows:       .\.venv\Scripts\Activate.ps1

pip install -e packages/esms_engine -e packages/esms_importers -e apps/api -e apps/worker

# Linux / macOS:
export APP_ENV=development
export DATABASE_URL="sqlite+aiosqlite:///$(pwd)/esms_dev.db"
uvicorn esms_api.main:app --reload --port 8000
```

In another terminal:

```bash
cd apps/web
npm install
npm run dev
```

### 3. Production Deployment

Configure `.env` with real credentials (`APP_ENV=production` requires a strong `APP_SECRET_KEY`):

```env
APP_ENV=production
APP_SECRET_KEY=replace-this-key-with-a-random-64-character-secret
DATABASE_URL=postgresql+asyncpg://user:password@host:5432/esms_modern
REDIS_URL=redis://host:6379/0
CORS_ORIGINS=https://your-domain.com
```

Apply migrations and build the static frontend:

```bash
cd apps/api && uv run alembic upgrade head
cd ../web && npm ci && npm run build
```

Serve `apps/web/dist` behind Nginx/Caddy (with SPA fallback to `index.html`) and proxy `/api` and `/ws` to `uvicorn esms_api.main:app --host 0.0.0.0 --port 8000`.

---

## 🏗️ Project Structure

```plaintext
esms-modern/
├── apps/
│   ├── api/                  # FastAPI, Async SQLAlchemy ORM, Alembic, JWT/Argon2 & services
│   ├── web/                  # React 18 + TypeScript + Vite web portal
│   └── worker/               # Async ARQ worker backed by Redis
├── packages/
│   ├── esms_engine/          # Pure deterministic engine (12/6 pos., AST, VAR, xG, narrator)
│   └── esms_importers/       # Classic ESMS compatible importer/exporter (.txt / .dat)
├── docs/screenshots/         # Web portal screenshots
├── start-local.bat           # 1-click launcher for Windows
├── start-local.ps1           # Auto-install and local startup script
├── docker-compose.yml        # PostgreSQL 16 + Redis 7
└── pyproject.toml            # Python workspace configuration
```

### Core API Endpoints (`/docs`)

| Group | Key Routes |
| :--- | :--- |
| **Auth & Setup** | `GET /api/auth/setup-status`, `GET/POST /api/auth/setup-admin`, `POST /api/auth/login`, `POST /api/auth/refresh` |
| **Competitions** | `GET/POST /api/leagues`, `GET /api/leagues/{id}/overview`, `POST .../schedule`, `POST .../advance-stage`, `GET/PUT .../settings` |
| **Teams** | `GET /api/teams`, `GET/PATCH /api/teams/{id}`, `GET /api/teams/{id}/export-txt`, `POST /api/admin/teams/transfermarkt-preview` |
| **Lineups** | `GET/PUT /api/matches/{id}/lineup/{tid}`, `POST /api/competitions/{cid}/rounds/{r}/lineups/check` |
| **Matches & Live** | `POST /api/matches/{id}/simulate-sync`, `GET /api/matches/{id}`, `GET .../export-report-txt`, `GET .../verify-integrity`, `WS /ws/matches/{id}` |
| **Import** | `POST /api/imports/dry-run`, `POST /api/imports/commit-roster` |

---

## 🧪 Testing & Code Quality

```bash
# Python Lint (Ruff)
uv run ruff check packages apps

# Python Tests (engine, importers, API & worker)
uv run pytest -v

# Frontend Tests (Vitest + Testing Library)
npm --prefix apps/web test

# Production Build (TypeScript + Vite)
npm --prefix apps/web run build
```

---

## 🔐 Built-in Security

- **No default accounts**: the first visit activates `/setup-admin` and permanently locks the form with `404` once the first `ADMIN` is registered.

- **Argon2 + JWT**: passwords hashed with Argon2 and sessions managed via *access/refresh tokens*.

- **RBAC & Pre-Match Secrecy**: managers can only edit their own club and can never inspect rival lineups before kickoff.

- **Anti-Re-Simulation**: per-match **HMAC-SHA256** cryptographic seal with a verifiable chain across the entire competition.

---

## 📃 License

This project is distributed under the [MIT](LICENSE) license.
