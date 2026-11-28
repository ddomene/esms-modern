# ⚽ ESMS Modern – Simulador Táctico y Portal de Competiciones de Fútbol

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
![Integrity](https://img.shields.io/badge/Antifraude-HMAC--SHA256-f59e0b?style=flat-square)

**ESMS Modern** es una plataforma completa de simulación táctica de fútbol y gestión de competiciones (ligas, copas, grupos y playoffs). Combina un **motor determinista en Python**, una **API REST/WebSocket con FastAPI** y un **portal web moderno en React + TypeScript**, manteniendo compatibilidad bidireccional con los archivos `.txt` y `*sht.txt` del clásico ESMS.

![Portal Oficial de Competiciones ESMS Modern](docs/screenshots/02-competition-hub.png)

---

## 🗺️ Hoja de Ruta (Próximas Versiones)

Esta es la hoja de ruta prevista para la evolución de **ESMS Modern** tras la primera versión estable (`v1.0`):

| Versión | Enfoque Principal | Estado |
| :--- | :--- | :--- |
| **v1.0** | Motor dual (12/6 pos), Portal Web Broadcast, Crónica Editorial, Sello SHA-256, Transfermarkt y Suite Admin | ![Publicado](https://img.shields.io/badge/Publicado-10b981?style=flat-square) |
| **v1.1** | Mercado de fichajes, presupuestos de club y webhooks automáticos a Discord / Telegram | ![Próxima](https://img.shields.io/badge/Pr%C3%B3xima%20Versi%C3%B3n-0ea5e9?style=flat-square) |
| **v1.2** | Archivo histórico multi-temporada, palmarés, récords y tarjetas gráficas PNG para foros | ![Planificado](https://img.shields.io/badge/Planificado-f59e0b?style=flat-square) |
| **v1.3** | Visor táctico 2D en Match Center, mapa de tiros `xG` y carrusel de jornada en directo | ![Planificado](https://img.shields.io/badge/Planificado-f59e0b?style=flat-square) |
| **v2.0** | Cantera y filiales, selecciones internacionales, multi-idioma total e imagen Docker todo-en-uno | ![Futuro](https://img.shields.io/badge/Futuro-64748b?style=flat-square) |

### Próximas mejoras previstas

- 💼 **v1.1 — Mercado de Fichajes, Economía y Notificaciones**: sistema de traspasos, cesiones e intercambios entre mánagers con validación de administrador; gestión económica por club (presupuestos, premios por clasificación y recaudación de estadio); y **Webhooks de Discord / Telegram** para publicar automáticamente resultados, crónicas y avisos de cierre de alineaciones.

- 📚 **v1.2 — Histórico Multi-Temporada, Palmarés y Gráficos para Foros**: archivo navegable de temporadas pasadas, vitrina de trofeos por club, récords históricos de goleadores/asistentes/MVPs, gráficas de evolución de habilidades tras cada `Rerater` y exportación en imagen PNG del *Once de la Jornada* y marcadores.

- 📡 **v1.3 — Matchday 2D y Carrusel de Jornada en Directo**: pizarra 2D en vivo sincronizada con el WebSocket del Match Center, mapa visual de disparos `xG` por zona del campo y vista *Multiconferencia* para seguir en directo todos los encuentros de una jornada simultáneamente.

- 🌐 **v2.0 — Cantera, Selecciones e Infraestructura Todo-en-Uno**: academia de jóvenes promesas y equipos filiales vinculados, convocatorias de selecciones para torneos internacionales, traducción completa de interfaz y narrador a múltiples idiomas y despliegue en un clic con contenedor Docker unificado (API + Web + PostgreSQL + Redis).

---

## 🎯 Punto de Partida

**ESMS Modern** parte del legado de **ESMS (*Electronic Soccer Management Simulator*)**, el histórico simulador de fútbol basado en texto plano que durante más de veinte años ha dado vida a cientos de ligas online y comunidades en foros. En el ecosistema clásico, toda la competición giraba en torno a binarios de consola en C (`esms`, `updtr`, `rerater`) y archivos de texto de columnas fijas: plantillas `.txt`, hojas de alineación `*sht.txt`, matrices tácticas (`tactics.dat`), reglas (`league.dat`) y plantillas de frases (`language.dat`).

Ese enfoque tenía virtudes que merecía la pena preservar a toda costa —ligero, transparente, determinista e intercambiable mediante `.txt`—, pero arrastraba fricciones importantes a la hora de dirigir ligas modernas:

- **Gestión manual y sin interfaz visual**: preparar alineaciones editando texto a mano, recoger hojas de cada mánager por correo o foro y validar manualmente sancionados, lesionados o formaciones ilegales provocaba errores frecuentes antes de cada jornada. **ESMS Modern** sustituye ese flujo por un portal web completo con control de acceso por roles (`ADMIN`, `MANAGER` y `VIEWER`), validación automática y secreto de alineación rival hasta el pitido inicial.

- **Sistema posicional anclado al pasado**: el ESMS tradicional trabajaba con un esquema reducido de 6 posiciones con dependencias rígidas de lateralidad y sin separar la velocidad como atributo propio. Aquí se introduce un **Modo Moderno de 12 posiciones sin lado** (`GK, LI, DF, LD, DM, MI, MF, MD, EI, AM, ED, FW`) junto con el atributo **Velocidad (`Vel`)**, sin obligar a abandonar a las ligas clásicas: cada competición puede configurarse también en **Modo Legacy FIFA** (6 posiciones y 27 columnas exactas).

- **Reglamento y realismo táctico desactualizados**: el motor original no contemplaba las reglas actuales del fútbol profesional (5 cambios en 3 ventanas + descanso, prórroga con sustitución extra, intervención del VAR ni analítica moderna). El nuevo motor incorpora todas estas mecánicas junto a métricas `xG`, `xA`, valoración individual `1.0–10.0`, mapa de ataques por carriles y fatiga progresiva ligada a la resistencia (`Sm`).

- **Órdenes condicionales limitadas y frágiles**: escribir condicionales a mano en `*sht.txt` resultaba poco intuitivo y muy sensible a errores de sintaxis. **ESMS Modern** añade un **parser AST completo** con expresiones compuestas (`ONCE`, `AND`, `OR`, `NOT`, paréntesis) respaldado por un constructor visual en la pizarra que sigue generando código compatible con `*sht.txt`.

- **Crónicas mecánicas y problema histórico de confianza**: los reportes clásicos repetían líneas muy cortas y, al ejecutarse en el PC del administrador, siempre existía la sombra de si un partido se había repetido hasta lograr un marcador favorable. Para resolver ambos frentes, el sistema combina una **Crónica Editorial periodística** mucho más rica con un **Sello Criptográfico HMAC-SHA256** encadenado que impide re-simular partidos y permite auditar cualquier resultado.

- **Herramientas fragmentadas para el ciclo de temporada**: antes había que encadenar programas externos para cuadrar calendarios, gestionar copas, ejecutar `updtr`, llevar la enfermería o lanzar el `rerater` entre temporadas. Ahora todo el ciclo deportivo convive en una única plataforma con persistencia transaccional ACID e importación directa desde **Transfermarkt** o ficheros `.txt`.

| Área | ESMS Clásico (Consola C) | ESMS Modern |
| :--- | :--- | :--- |
| **Interfaz** | Binarios CLI y edición manual de texto | Portal Web completo con roles (`ADMIN`, `MANAGER`, `VIEWER`) |
| **Sistema posicional** | 6 posiciones clásicas con lados | **Modo Moderno (12 posiciones sin lado)** y **Modo Legacy FIFA (6 pos · 27 cols)** |
| **Atributos y reglas** | Sin velocidad, 3 cambios, sin VAR | Atributo **Velocidad (`Vel`)**, **5 cambios en 3 ventanas**, prórroga, penaltis y **VAR** |
| **Órdenes tácticas** | Sintaxis plana básica | **Parser AST completo** (`ONCE`, `AND`, `OR`, `NOT`, paréntesis) + constructor visual |
| **Crónica del partido** | Líneas cortas repetitivas | **Crónica Editorial periodística** (6 secciones + pulso cada 15') + **reporte `.txt`** |
| **Antifraude** | Confianza manual | **Sello Criptográfico HMAC-SHA256** encadenado + bloqueo contra re-simulación |
| **Clubes y torneos** | Calendarios externos manuales | Ligas, Copas, Grupos + Brackets estilo Champions e **importación desde Transfermarkt** |

---

## 🧩 Módulos Incluidos

| Módulo | Descripción |
| :--- | :--- |
| 🏆 **Competición** | ![Competición](https://img.shields.io/badge/Clasificaci%C3%B3n%2C%20zonas%2C%20rachas%2C%20grupos%2C%20brackets%20y%20jornadas-10b981?style=flat-square) |
| 📺 **Match Center** | ![Match Center](https://img.shields.io/badge/Scorebug%20TV%2C%20Cr%C3%B3nica%20Editorial%2C%20Replay%20WebSocket%20y%20Sello%20SHA--256-0ea5e9?style=flat-square) |
| 📋 **Pizarra (12 Pos.)** | ![Pizarra](https://img.shields.io/badge/Campo%20Drag--and--Drop%2C%20presets%20y%20constructor%20visual%20de%20%C3%B3rdenes%20AST-10b981?style=flat-square) |
| 👥 **Plantilla (.txt)** | ![Plantilla](https://img.shields.io/badge/Estad%C3%ADsticas%20ordenables%20y%20exportaci%C3%B3n%20exacta%2031%20%2F%2027%20columnas-64748b?style=flat-square) |
| 🔐 **Setup Inicial (`/setup-admin`)** | ![Setup Admin](https://img.shields.io/badge/Alta%20%C3%BAnica%20del%20primer%20Admin%20y%20bloqueo%20permanente%20Error%20404-ef4444?style=flat-square) |
| 🌍 **Admin · Competiciones** | ![Admin Competiciones](https://img.shields.io/badge/Ligas%2C%20Copas%2C%20Champions%2C%20Playoffs%2C%20plantillas%20y%20Transfermarkt-f59e0b?style=flat-square) |
| 🛡️ **Admin · Equipos** | ![Admin Equipos](https://img.shields.io/badge/Alta%20por%20.txt%20o%20Transfermarkt%2C%20escudos%2C%20estadios%20y%20m%C3%A1nagers-f59e0b?style=flat-square) |
| 📂 **Validador de Alineaciones** | ![Validador](https://img.shields.io/badge/Revisi%C3%B3n%20de%20carpeta%20de%20jornada%2C%20Auto--Fix%20de%20Fallos%20y%20442T-0ea5e9?style=flat-square) |
| 📥 **Importar ESMS** | ![Importar](https://img.shields.io/badge/Importaci%C3%B3n%20cl%C3%A1sica%20.txt%20%2F%20.dat%20con%20diagn%C3%B3stico%20dry--run-64748b?style=flat-square) |
| ⚙️ **Configuraciones** | ![Configuraciones](https://img.shields.io/badge/Modo%20Modern%20%2F%20Legacy%2C%20matriz%20t%C3%A1ctica%2C%20factor%20local%20y%20reglas-64748b?style=flat-square) |
| ⚡ **updtr · Entre Jornadas** | ![updtr](https://img.shields.io/badge/Recuperaci%C3%B3n%20f%C3%ADsica%20inteligente%20Liga%20%2B%20Copa%20y%20sanciones-10b981?style=flat-square) |
| 🏥 **Enfermería** | ![Enfermería](https://img.shields.io/badge/Gesti%C3%B3n%20centralizada%20de%20lesiones%20y%20reducci%C3%B3n%20de%20jornadas-ef4444?style=flat-square) |
| 📈 **Rerater y Temporada** | ![Rerater](https://img.shields.io/badge/Progresi%C3%B3n%20por%20edad%20y%20posici%C3%B3n%20con%20cierre%20de%20temporada-f59e0b?style=flat-square) |

### Detalle de cada módulo

- 🏆 **Competición**: página central de seguimiento deportivo. Muestra la cabecera *Hero* de la competición con barra de progreso y líder actual, la tabla de clasificación con zonas de ascenso/playoff/descenso y pips de racha (`V`/`E`/`D`), tablas por grupos y cuadros eliminatorios (brackets) cuando aplica, más el calendario navegable por *Primera Vuelta*, *Segunda Vuelta* y *Eliminatorias* con exportación de calendario en PNG y descarga de paquetes ZIP por jornada.

- 📺 **Match Center**: centro de análisis y retransmisión de cada encuentro. Reúne el marcador TV (*Scorebug*), 12 barras comparativas de estadísticas, ficha oficial de alineaciones enfrentadas en formato ESMS, certificado criptográfico antifraude auditable en vivo, **Crónica Editorial del Partido** con pulso ofensivo cada 15 minutos, *box score* completo, descarga del reporte `.txt` y **Replay en Vivo por WebSocket** con control de velocidad y pausa.

- 📋 **Pizarra (12 Pos.)**: entorno táctico interactivo para que mánagers y administradores confeccionen sus alineaciones sin editar texto a mano. Permite arrastrar y soltar jugadores sobre el campo de 12 posiciones sin lado (o 6 en Modo Legacy), aplicar presets (`4-3-3`, `4-2-3-1`, `4-4-2`, `3-5-2`), fijar táctica base, intensidad (`AGG 1–20`), lanzador de penaltis (`PK`), gestionar suplentes reglamentarios y construir visualmente órdenes condicionales AST o pegar/descargar archivos `*sht.txt`.

- 👥 **Plantilla (.txt)**: ficha oficial de vestuario de cada club. Incluye métricas agregadas (total de jugadores, edad media, forma física media, pichichi y bajas disponibles), tabla completa ordenable por jerarquía posicional (`GK → FW`) o por cualquier atributo/estadística, edición rápida del nombre corto (`abbr`) para administradores, previsualización inline y exportación estricta a `.txt` de 31 columnas (Modern) o 27 columnas (Legacy).

- 🔐 **Setup Inicial (`/setup-admin`)**: guardián de seguridad del primer arranque. Cuando la base de datos no tiene ninguna cuenta `ADMIN`, redirige automáticamente cualquier visita al formulario de alta del administrador principal; en cuanto se crea esa cuenta, la ruta web y los endpoints `GET`/`POST /api/auth/setup-admin` quedan bloqueados para siempre devolviendo **HTTP 404 Not Found**.

- 🌍 **Admin · Competiciones**: centro de diseño y gobierno de torneos. Permite crear ligas (1/2 vueltas), copas directas/dobles y torneos mixtos de Grupos + Eliminatorias (incluido formato Champions), configurar zonas y playoffs escalonados, guardar plantillas reutilizables, generar calendarios automáticos o manuales, avanzar de fase, gestionar ascensos/descensos e importar divisiones completas desde Transfermarkt.

- 🛡️ **Admin · Equipos**: gestor global de clubes de toda la plataforma. Permite filtrar clubes por competición, crear equipos subiendo archivos `.txt` clásicos o importándolos desde Transfermarkt, buscar escudos automáticamente, editar nombre corto (`abbr`), estadio y mánager asignado, y controlar el tamaño de cada plantilla.

- 📂 **Validador de Alineaciones**: integrado directamente en la barra de cada jornada para administradores que gestionan hojas `*sht.txt` locales. Permite abrir la carpeta de la jornada en el sistema operativo, validar de golpe todos los equipos clasificándolos en `OK`, `Fallos` o `KO` (no presentado), inspeccionar cada infracción concreta, reparar errores automáticamente con **Auto-Fix** y generar la alineación reglamentaria `442T` para los equipos en estado `KO`.

- 📥 **Importar ESMS**: capa anticorrupción pensada para migrar ligas históricas sin riesgos. Permite cargar plantillas clásicas (`25/27/31` columnas), hojas `*sht.txt`, `tactics.dat` y `league.dat` ejecutando primero un diagnóstico **`dry-run`** que detecta formato, avisos y equivalencias antes de confirmar el volcado en base de datos.

- ⚙️ **Configuraciones**: panel fino del simulador por competición. Controla el modo de motor (`MODERN` o `LEGACY`), límites mínimo y máximo de suplentes, activación de prórroga y penaltis, ventaja de campo local, matriz completa de bonos tácticos y las reglas de cadencia y tramos de edad/posición del `Rerater`.

- ⚡ **updtr · Entre Jornadas**: sustituye al ejecutable clásico `updtr` con un dashboard centralizado que analiza qué clubes disputaron Liga, Copa o descansaron en el tramo actual, habilita recuperación completa (`FULL`) o estándar según participación, descuenta sanciones y registra trazabilidad (`+Fit`) por equipo.

- 🏥 **Enfermería**: panel médico unificado de toda la plataforma para supervisar jugadores lesionados (`Inj > 0`), controlar duraciones mínimas configurables y aplicar reducciones de jornadas de lesión o altas médicas de forma ordenada entre fechas.

- 📈 **Rerater y Temporada**: automatiza el cierre de ciclos y temporadas. Ejecuta progresiones y regresiones de habilidades según tramos de edad y posición con bloqueo anti-duplicado para evitar ejecutar dos veces el mismo periodo, y gestiona el envejecimiento y transición limpia a la nueva temporada.

---

## ✨ Novedades Principales

### 1. Motor de Simulación Determinista Dual (`Modern` y `Legacy FIFA`)

El corazón de `packages/esms_engine` es un motor escrito en Python puro, sin acoplamiento a la web ni a la base de datos, completamente determinista a partir de su semilla (`seed`):

- **Dos modos reglamentarios seleccionables por competición**:

  - **Modo Moderno**: 12 posiciones sin lado (`GK`, `LI`, `DF`, `LD`, `DM`, `MI`, `MF`, `MD`, `EI`, `AM`, `ED`, `FW`), atributo `Vel` (velocidad de desborde, repliegue y duelos en banda), exportación estricta en **31 columnas `.txt`**, y regla FIFA de **5 cambios en 3 ventanas** más descanso y cambio extra en prórroga.

  - **Modo Legacy FIFA**: compatibilidad directa con comunidades clásicas de **6 posiciones**, **27 columnas `.txt`** y banquillos de hasta **12 suplentes**.

- **Dinámica real de partido**: duelo territorial por los tres carriles (*Banda Izquierda*, *Carril Central*, *Banda Derecha*), peso táctico de la matriz de enfrentamientos y de la agresividad (`AGG 1–20`), fatiga progresiva dependiente de `Sm` que impacta en el rendimiento y en el `Fit` final, disciplina `+2 / +10 DP` con acumulación de sanciones (`SUS`), rebotes, segundas jugadas, salidas del portero, lesiones y reacciones en el banquillo.

- **VAR tipado y analítica avanzada**: revisiones reales de VAR (gol anulado, penalti confirmado o anulado, revisión a roja directa), cálculo de goles esperados (`xG`) y asistencias esperadas (`xA`), valoración individual `1.0–10.0` y designación automática del **MVP (`MoM`)**.

### 2. Parser AST de Órdenes Condicionales y Secreto Táctico

Las instrucciones de banquillo dejan de ser cadenas frágiles y pasan a compilarse mediante un **Árbol de Sintaxis Abstracta (AST)**:

- Admite acciones `TACTIC`, `SUB`, `CHANGEPOS`, `CHANGEAGG` y `CHANGEPK` combinadas con el modificador `ONCE` (ejecución única) y lógica booleana completa (`AND`, `OR`, `NOT` y paréntesis).

- Soporta predicados avanzados como minuto (`MIN`), diferencia en el marcador (`SCORE`), fatiga (`FITNESS`), expulsiones propias o rivales (`TEAM_RED`, `OPP_RED`), tiempo añadido (`ADDED_TIME`), fase (`PHASE`) y lanzador de penaltis (`PK_TAKER`).

- Incluye un constructor visual paso a paso en la pizarra, compatibilidad de pegado/descarga con `*sht.txt` clásico y **secreto pre-partido** garantizado por la API para que ningún mánager rival vea las tácticas enviadas antes del encuentro.

### 3. Crónica Periodística Editorial y Reporte Oficial `.txt`

El servicio `match_report_service.py` junto con `narrator.py` eleva la presentación de cada partido en dos formatos simultáneos:

- **Crónica Editorial en el portal web**: genera un titular contextual (consciente de remontadas, goles tempraneros, agónicos, prórrogas, dobletes, hat-tricks y revulsivos desde el banquillo), etiquetas narrativas, antesala táctica con perfil arbitral, **6 secciones de prosa periodística** (*Veredicto y pulso general*, *Relato del partido*, *Duelo de pizarras y lectura táctica*, *Nombres propios*, *Arbitraje, disciplina y banquillos* y *Ficha de goleadores*) y una barra de **Ritmo Ofensivo por Tramos de 15 minutos**.

- **Reporte Clásico ESMS `.txt`**: conserva la estructura mítica de alineaciones enfrentadas y minuto a minuto lista para publicar en foros, ahora enriquecida con *Antesala del encuentro*, lecturas tácticas al descanso y al pitido final, columna ASCII de *Pulso* y la sección *El Análisis del Cronista*.

### 4. Sello Criptográfico Antifraude (ESMS Security Seal)

Para blindar la limpieza competitiva en cualquier liga online:

- Cada partido simulado recibe un sello **HMAC-SHA256** único encadenado al partido anterior de la misma competición (*Hash Chain*), acompañado de la huella criptográfica de las plantillas y alineaciones previas al encuentro y del marcador/crónica final.

- El backend bloquea re-simulaciones sobre partidos ya disputados y contabiliza cualquier intento bloqueado.

- Cualquier usuario puede pulsar **Auditar Sello en Vivo** en Match Center o pegar un archivo `.txt` exportado para comprobar si el reporte coincide exactamente con la simulación oficial y no ha sido alterado.

### 5. Motor Completo de Competiciones, Brackets e Importación desde Transfermarkt

- **Formatos soportados de fábrica**: Ligas a 1 o 2 vueltas (calendario equilibrado por método de Berger), Copas de eliminatoria directa (partido único o ida y vuelta con prórroga y penaltis), torneos de **Fase de Grupos + Eliminatorias** (incluyendo formato *Champions League* de grupo único de 32 equipos, 8 jornadas, Top 8 directo + 16 a ronda previa) y **Playoffs escalonados** (con zonas configurables de ascenso directo, exención de 1.ª ronda BYE, promoción de permanencia y descenso directo).

- **Gestión flexible**: generación automática o programación manual jornada a jornada, guardado de **plantillas reutilizables de torneo**, exportación del calendario en **imagen PNG** lista para foros y descarga en **ZIP** de toda la jornada (reportes + plantillas actualizadas).

- **Puente con Transfermarkt y archivos clásicos**: analiza divisiones completas o clubes individuales desde URLs de Transfermarkt (trayendo escudos, estadios, mánagers y plantillas con medias calibradas), además de ofrecer importación clásica con `dry-run` (`25/27/31` cols, `*sht.txt`, `.dat`) y un **Validador de Carpeta de Alineaciones** que revisa hojas locales (`OK` / `Fallos` / `KO`), corrige errores automáticamente (`Auto-Fix`) y genera alineación reglamentaria `442T` para clubes no presentados.

### 6. Ciclo Completo de Temporada y Arranque Limpio (`/setup-admin` + `404`)

- **Herramientas integradas entre jornadas y temporadas**:

  - **`updtr` centralizado**: aplica recuperación física inteligente diferenciando clubes que disputan doble competición (Liga + Copa) frente a clubes con descanso, dejando trazabilidad (`+Fit`).

  - **Enfermería**: panel dedicado para controlar lesionados, reducir jornadas de baja con reglas configurables y gestionar altas médicas.

  - **`Rerater` y Cierre de Temporada**: progresiones y regresiones configurables por posición y edad con bloqueo anti-duplicado por ciclo y transición limpia a la siguiente campaña.

- **Seguridad desde el minuto cero**: el proyecto se entrega completamente en blanco, sin ligas demo ni cuentas por defecto. En la primera visita, el portal detecta que no existe ningún administrador y redirige a `/setup-admin`; una vez creada la cuenta principal, tanto la ruta web como los endpoints `/api/auth/setup-admin` devuelven **Error 404** de forma permanente.

---

## 🖼️ Recorrido por el Endpoint Web

### 🔐 1. Primer Arranque Seguro (`/setup-admin`) y Bloqueo 404

Al iniciar con una base de datos vacía, el portal detecta que no existe ningún administrador y redirige automáticamente a `/setup-admin`. Una vez creada la cuenta principal, tanto la ruta web como `GET` y `POST /api/auth/setup-admin` devuelven permanentemente **HTTP 404 Not Found**.

![Formulario Inicial de Alta de Administrador](docs/screenshots/01-setup-admin.png)

---

### 🏆 2. Portal de Competición (`Competición`)

- Cabecera **Hero** con barra de progreso de temporada y ficha del líder actual.

- Clasificación interactiva con escudos, zonas configurables de ascenso/playoff/descenso, diferencia de goles coloreada y pips de racha (`V` / `E` / `D`).

- Navegación por vueltas (*Primera Vuelta*, *Segunda Vuelta*, *Eliminatorias*), selector jornada a jornada, descarga de **imagen PNG del calendario**, **paquete ZIP de jornada** y validador de carpeta de alineaciones.

![Portal de Competición y Jornadas](docs/screenshots/02-competition-hub.png)

---

### 📺 3. Match Center, Sello SHA-256 y Crónica Editorial (`Match Center`)

- **Scorebug Broadcast** con 12 barras comparativas, ficha oficial de alineaciones ESMS lado a lado y registro de sustituciones.

- **Certificado Criptográfico de Unicidad** con auditoría en vivo y verificador de reportes `.txt`.

- **Crónica Editorial del Partido** con antesala, 6 bloques analíticos, pulso por bloques de 15 minutos, *box score* completo y **Replay en Vivo por WebSocket** (`1x`, `2x`, `5x` o instantáneo).

![Match Center con Marcador Broadcast, Sello SHA-256 y Crónica Editorial](docs/screenshots/03-match-center-chronicle.png)

---

### 📄 Anatomía del Reporte Oficial (`.txt`) — Mejoras frente a ESMS Clásico

Además de la vista interactiva en Match Center, cada partido sigue generando su archivo **`.txt` descargable** listo para publicar en foros. A continuación se muestran **extractos reales generados por el motor** donde se aprecian las mejoras respecto al reporte clásico:

#### 1. Ficha de Alineaciones de 12 Posiciones y Antesala del Encuentro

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

**Qué mejora respecto a ESMS clásico:** conserva la icónica presentación de onces enfrentados (`GK | GK`, `SUB | SUB`) para que cualquier veterano se sienta en casa, pero incorpora el sistema detectado automáticamente (`4-1-3-2 N`), las **12 posiciones sin lado** (`LI`, `LD`, `DM`, `MI`, `MD`, `EI`), datos de estadio/técnicos/árbitro y una **Antesala editorial** que contextualiza el planteamiento táctico y el criterio arbitral antes del minuto 1.

#### 2. Crónica Minuto a Minuto Estilo ESMS+, Jugadas Encadenadas y Lectura al Descanso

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

**Qué mejora respecto a ESMS clásico:** frente a las acciones aisladas de 2 líneas del ESMS antiguo, aquí las jugadas se **encadenan con continuidad realista** (remate al larguero → balón dividido → segundo remate a bocajarro; falta → ley de la ventaja `(REF)` → centro al área; tiro taponado → córner → remate de cabeza), se detalla el motivo real del **tiempo añadido**, se añaden **notas de contexto en los goles** (`¡Doblete letal!`, remontadas, goles agónicos o de revulsivo) y una **lectura táctica al descanso y al final** con el balance real del partido.

#### 3. Box Score Ampliado (`Vel`, `Sot`, `ABs`, `Fit`, `Rat`) y Ritmo Ofensivo con Pulso ASCII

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

**Qué mejora respecto a ESMS clásico:** el *box score* muestra de un vistazo los nuevos atributos (`Sm`, `Vel`), tiros entre palos (`Sot`), variación exacta de puntos de habilidad ganados o perdidos en el partido (`KAb`, `TAb`, `PAb`, `SAb`), fatiga final (`Fit`) y calificación `1.0–10.0` (`Rat`). Además, añade una tabla de **Ritmo Ofensivo cada 15 minutos** con barras ASCII de `Pulso` que permite leer en texto plano cómo cambió el dominio del partido (por ejemplo, el asedio visitante en `76-90'+` tras la expulsión local en el `70'`).

#### 4. El Análisis del Cronista y Certificado Criptográfico Antifraude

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

**Qué mejora respecto a ESMS clásico:** cierra el `.txt` con una **crónica periodística completa** lista para copiar y pegar directamente en el foro de la comunidad (titular dinámico, etiquetas clave y 6 secciones de prosa coherentes con los eventos reales) seguida del **Certificado Criptográfico `ESMS SECURITY SEAL`**, que incluye el sello HMAC-SHA256, el eslabón encadenado de la competición y las huellas SHA-256 de onces y marcador para que cualquier mánager pueda verificar que el partido se simuló una sola vez y no fue manipulado.

---

### 📋 4. Pizarra Táctica Interactiva (`Pizarra (12 Pos.)`)

- Campo gráfico **Drag-and-Drop** sobre las 12 posiciones sin lado con presets tácticos (`4-3-3`, `4-2-3-1`, `4-4-2`, `3-5-2`), *Auto XI*, intensidad (`AGG 1–20`), lanzador de penaltis (`PK`) y banquillo reglamentario (`5–12` suplentes).

- **Constructor visual de órdenes condicionales (AST DSL)** e importación/exportación directa de `*sht.txt`.

- Secreto pre-partido: las alineaciones enviadas permanecen ocultas a rivales hasta la simulación.

![Pizarra Táctica Interactiva de 12 Posiciones](docs/screenshots/04-tactics-board.png)

---

### 👥 5. Plantilla y Exportación `.txt` (`Plantilla (.txt)`)

- Cabecera de vestuario con métricas del club (*Plantilla Activa*, *Edad Media*, *Forma Física*, *Pichichi* y *Disponibilidad*).

- Tabla ordenable por jerarquía posicional (`GK → FW`) o por cualquier estadística individual, con vista previa y exportación directa en formato `.txt` de 31 o 27 columnas.

![Plantilla del Club y Exportación .txt](docs/screenshots/05-squad-roster.png)

---

### ⚙️ 6. Suite de Administración (`Gestión · Solo ADMIN`)

Al iniciar sesión como `ADMIN` se despliega el bloque **`GESTIÓN`** en la barra de navegación con los 7 paneles administrativos necesarios para dirigir desde una única liga entre amigos hasta una pirámide completa de divisiones, copas nacionales y competiciones continentales.

![Panel de Administración de Competiciones y Transfermarkt](docs/screenshots/06-admin-competitions.png)

#### Cómo crear una Liga (Divisiones, Vueltas, Zonas y Playoffs)

En **Admin · Competiciones** selecciona el tipo **Liga Regular / División** y configura paso a paso:

1. **Identidad y motor ESMS**: define el nombre de la división (por ejemplo, *Primera División*), un `slug` opcional y elige el formato de motor: **Modo Moderno** (`12` posiciones · `31` columnas) o **Modo Legacy FIFA** (`6` posiciones · `27` columnas · hasta `12` suplentes).

2. **Formato de vueltas y calendario**: elige entre **Solo Ida** (`LEAGUE_SINGLE`), **Ida y Vuelta** (`LEAGUE_DOUBLE`, generado con algoritmo equilibrado de Berger alternando local/visitante) o **N.º de jornadas personalizado**. También puedes decidir si el calendario se genera automáticamente al crear la competición o en modo **Manual jornada a jornada** para emparejar cada fecha a tu criterio desde el propio dashboard.

3. **Zonas de Clasificación y Playoffs Escalonados**: define cuántas plazas corresponden a **Ascensos directos**, **Playoff exento de 1.ª ronda (BYE)**, **Playoff que juega 1.ª ronda**, **Promoción de permanencia** y **Descensos directos** (incluye un preset rápido de *Playoff Escalonado* `2 dir · 3.º–4.º BYE · 5.º–8.º`). La tabla de clasificación colorea automáticamente cada zona y construye el cuadro prefijado del playoff cuando corresponde.

4. **Selección de participantes y ascensos/descensos**: marca los clubes participantes (puedes filtrar clubes de otras competiciones o crear equipos nuevos después). Cuando la liga finaliza, dispones de controles dedicados para ejecutar **ascensos y descensos** entre divisiones regulares sin mezclar copas.

#### Cómo crear Copas, Torneos de Grupos + Eliminatorias (Champions) y Plantillas

En **Admin · Competiciones** selecciona **Copa / Torneo** para diseñar competiciones a medida:

1. **Eliminatoria directa (`KNOCKOUT_SINGLE` / `KNOCKOUT_DOUBLE`)**: define el número de participantes y configura cada ronda eliminatoria (Octavos, Cuartos, Semifinales y Final), eligiendo individualmente qué rondas se disputan a **Ida y Vuelta** y cuáles a **Partido Único** (por ejemplo, eliminatorias a doble partido y Final a partido único con prórroga y tanda de penaltis).

2. **Fase de Grupos + Eliminatorias (`GROUPS_THEN_KNOCKOUT`)**:

   - Soporta tanto **múltiples grupos clásicos** (p. ej. 4 grupos de 4 equipos) como **Grupo Único estilo Champions League** (p. ej. 32 equipos, 8 jornadas en liga única, Top 8 clasificados directos a Octavos + 16 clubes a Ronda Previa / Play-off).

   - Configura tamaño de grupo, calendario de grupos (una vuelta, doble vuelta o jornadas personalizadas), número de clasificados directos y de ronda previa por grupo, y orden de cruces fijo o sorteo aleatorio.

   - Genera automáticamente el **Cuadro Prefijado (Bracket)** donde cada cruce muestra los slots de clasificación y, una vez completada una fase, el botón **Avanzar a Siguiente Fase / Ronda Eliminatoria** resuelve los clasificados y crea los partidos de la ronda siguiente.

3. **Plantillas reutilizables de torneo**: marca *Guardar este formato como plantilla reutilizable* al crear cualquier liga o copa (por ejemplo, *Formato Copa del Rey* o *Champions 32*) para reutilizar o editar esa estructura en futuras temporadas con un solo clic.

4. **Rondas manuales y gestión de calendario**: si prefieres sorteos en directo o calendarios personalizados, activa **Manual jornada a jornada / ronda a ronda** y usa `+ Programar Jornada / Ronda Manual` en el dashboard para emparejar equipos disponibles (a 1 partido o ida/vuelta), o borra y regenera el calendario completo si aún necesitas reajustar participantes.

![Constructor de Copas, Fase de Grupos y Cuadro Prefijado de Eliminatorias](docs/screenshots/07-admin-cup-groups.png)

#### Cómo importar Ligas enteras y Equipos desde Transfermarkt

ESMS Modern integra un importador real de **Transfermarkt** en dos niveles para poblar tus competiciones en minutos con plantillas realistas:

- **Importar una división completa desde Transfermarkt (en `Admin · Competiciones`)**:

  1. Pega la URL oficial de la competición de Transfermarkt en el campo inferior (por ejemplo: `https://www.transfermarkt.es/laliga/startseite/wettbewerb/ES1`).

  2. Pulsa **Analizar División Transfermarkt**: el backend consulta los clubes de la división y muestra una tabla interactiva con cada equipo, su escudo y una abreviatura sugerida (`abbr`).

  3. Marca o desmarca qué clubes deseas importar y edita cualquier abreviatura (`abbr`) antes de confirmar.

  4. Pulsa **Crear Nueva Liga**: el sistema crea la competición, importa automáticamente las plantillas de los clubes seleccionados (convirtiendo posiciones de Transfermarkt al sistema ESMS `GK..FW` y calibrando medias `St/Tk/Ps/Sh/Sm/Vel/Ag` a partir de perfil y valor de mercado), rellena escudos/estadios y genera el calendario si así lo marcaste.

- **Importar equipos individuales desde Transfermarkt o desde `.txt` (en `Admin · Equipos`)**:

  1. Pega la URL de un club concreto de Transfermarkt y pulsa **Previsualizar Club**: verás el listado completo de futbolistas con edad, nacionalidad, posición mapeada a ESMS, valor de mercado y medias sugeridas, junto con el **estadio** y el **escudo** detectados automáticamente.

  2. Ajusta la abreviatura (`abbr`), liga destino o datos del club y confirma el alta; el equipo queda listo para jugar inmediatamente y puedes exportar su plantilla en `.txt` (31 o 27 columnas) en cualquier momento desde **Plantilla (.txt)**.

  3. Si ya tienes clubes de una comunidad ESMS anterior, también puedes darlos de alta subiendo directamente su archivo **`.txt` clásico** (con detección de duplicados y conversión automática) o usar el botón **Escudo** en la tabla de equipos para buscar y asignar el escudo oficial desde Transfermarkt a cualquier club existente.

![Gestión Global de Equipos, Ascensos/Descensos e Importación desde Transfermarkt o .txt](docs/screenshots/08-admin-teams-transfermarkt.png)

#### Operativa de Jornada y Mantenimiento de Temporada

- **Control de carpeta de alineaciones por jornada**: desde la tarjeta de cada jornada el administrador dispone de **Abrir Carpeta**, **Comprobar Alineaciones** (clasifica cada club en `OK`, `Fallos` o `KO` mostrando errores exactos, con botón **Corregir** para reparación automática y **Generar 442T** para clubes no presentados) y **Simular Jornada X** para ejecutar todos los partidos pendientes en lote.

- **Configuración avanzada del simulador (`Configuraciones`)**: permite alternar presets (*Moderno ESMS*, *Legacy FIFA*, *Clásico ESMS 1999*), ajustar ventaja local, sustituciones, reglas de VAR/disciplina, progresión de `ABs`, matriz táctica e importación/exportación de `league.dat`.

![Configuraciones del Simulador — Presets, Motor, VAR y Matriz Táctica](docs/screenshots/09-admin-settings-tactics.png)

- **Recuperación entre jornadas (`updtr`), Enfermería y `Rerater`**: aplica recuperación física diferenciando clubes con partidos recientes frente a clubes con descanso, supervisa jugadores cansados, lesionados (`les.`) y sancionados (`san.`), descarga plantillas en ZIP y ejecuta el salto de ciclo o temporada en **Rerater y Temporada**.

![Dashboard Centralizado updtr — Recuperación Física Entre Jornadas y Control de Plantillas](docs/screenshots/10-admin-updtr-recovery.png)

---

## 🔧 Requisitos Previos

1. 🐍 **Python 3.11 o superior** ([python.org](https://www.python.org/downloads/) — marca *"Add Python to PATH"* en Windows).

2. 🟢 **Node.js 20 LTS o superior** ([nodejs.org](https://nodejs.org/)).

3. 🐳 **Docker Desktop** *(opcional, solo si deseas usar PostgreSQL 16 + Redis 7 en lugar de SQLite local)*.

---

## 🚀 Arranque Rápido en Local (1-Clic en Windows)

Pensado para que solo tengas que instalar Python y Node.js y ejecutar el lanzador:

1. Clona o descarga el repositorio.

2. Haz doble clic en **`start-local.bat`** (o ejecuta `.\start-local.ps1` en PowerShell).

```powershell
git clone https://github.com/ddomene/esms-modern.git
cd esms-modern
.\start-local.ps1
```

El script automatiza todo el proceso:

- Detecta Python del sistema y crea `.venv` automáticamente *(sin requerir `uv`)*.

- Comprueba una por una todas las librerías de Python necesarias y **instala automáticamente las que falten**.

- Instala `node_modules` en `apps/web` si no existen.

- Inicia el backend FastAPI en `http://127.0.0.1:8000` (creando automáticamente las tablas vacías en `esms_dev.db`).

- Inicia el portal web en `http://localhost:5173` y abre `/setup-admin` para dar de alta tu cuenta de administrador.

Parámetros opcionales disponibles:

```powershell
.\start-local.ps1 -ApiPort 8000 -WebPort 5173   # Cambiar puertos
.\start-local.ps1 -ForceRestart                 # Reiniciar procesos previos en esos puertos
.\start-local.ps1 -NoBrowser                    # No abrir navegador automáticamente
.\start-local.ps1 -SeedDemo                     # Opcional: cargar liga demo de prueba
```

---

## 🛠️ Instalaciones Alternativas

### 1. Entorno Completo con Docker Compose (PostgreSQL 16 + Redis 7 + Worker ARQ)

```bash
cp .env.example .env
docker compose up -d
uv sync --dev
cd apps/api && uv run alembic upgrade head && cd ../..

# Terminal 1: API FastAPI
uv run uvicorn esms_api.main:app --reload --port 8000

# Terminal 2: Worker ARQ (opcional para colas /queue)
uv run arq esms_worker.tasks.WorkerSettings

# Terminal 3: Frontend Web
cd apps/web && npm install && npm run dev
```

### 2. Instalación Manual Ligera con SQLite (Linux / macOS / Windows)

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

En otra terminal:

```bash
cd apps/web
npm install
npm run dev
```

### 3. Despliegue en Producción

Configura `.env` con credenciales reales (`APP_ENV=production` exige una clave `APP_SECRET_KEY` robusta):

```env
APP_ENV=production
APP_SECRET_KEY=cambia-esta-clave-por-un-secreto-aleatorio-de-64-caracteres
DATABASE_URL=postgresql+asyncpg://usuario:clave@host:5432/esms_modern
REDIS_URL=redis://host:6379/0
CORS_ORIGINS=https://tu-dominio.com
```

Aplica migraciones y compila el frontend estático:

```bash
cd apps/api && uv run alembic upgrade head
cd ../web && npm ci && npm run build
```

Sirve `apps/web/dist` con Nginx/Caddy (con fallback SPA a `index.html`) y haz proxy de `/api` y `/ws` hacia `uvicorn esms_api.main:app --host 0.0.0.0 --port 8000`.

---

## 🏗️ Estructura del Proyecto

```plaintext
esms-modern/
├── apps/
│   ├── api/                  # FastAPI, ORM SQLAlchemy Async, Alembic, JWT/Argon2 y servicios
│   ├── web/                  # Portal React 18 + TypeScript + Vite
│   └── worker/               # Worker asíncrono ARQ sobre Redis
├── packages/
│   ├── esms_engine/          # Motor determinista puro (12/6 pos, AST, VAR, xG, narrador)
│   └── esms_importers/       # Importador/exportador compatible con ESMS clásico (.txt / .dat)
├── docs/screenshots/         # Capturas del portal web
├── start-local.bat           # Lanzador 1-clic para Windows
├── start-local.ps1           # Script de instalación automática y arranque local
├── docker-compose.yml        # PostgreSQL 16 + Redis 7
└── pyproject.toml            # Configuración del workspace Python
```

### Endpoints Principales de la API (`/docs`)

| Grupo | Rutas Clave |
| :--- | :--- |
| **Auth y Setup** | `GET /api/auth/setup-status`, `GET/POST /api/auth/setup-admin`, `POST /api/auth/login`, `POST /api/auth/refresh` |
| **Competiciones** | `GET/POST /api/leagues`, `GET /api/leagues/{id}/overview`, `POST .../schedule`, `POST .../advance-stage`, `GET/PUT .../settings` |
| **Equipos** | `GET /api/teams`, `GET/PATCH /api/teams/{id}`, `GET /api/teams/{id}/export-txt`, `POST /api/admin/teams/transfermarkt-preview` |
| **Alineaciones** | `GET/PUT /api/matches/{id}/lineup/{tid}`, `POST /api/competitions/{cid}/rounds/{r}/lineups/check` |
| **Partidos y Live** | `POST /api/matches/{id}/simulate-sync`, `GET /api/matches/{id}`, `GET .../export-report-txt`, `GET .../verify-integrity`, `WS /ws/matches/{id}` |
| **Importación** | `POST /api/imports/dry-run`, `POST /api/imports/commit-roster` |

---

## 🧪 Pruebas y Calidad de Código

```bash
# Lint Python (Ruff)
uv run ruff check packages apps

# Tests Python (engine, importers, API y worker)
uv run pytest -v

# Tests Frontend (Vitest + Testing Library)
npm --prefix apps/web test

# Build de producción (TypeScript + Vite)
npm --prefix apps/web run build
```

---

## 🔐 Seguridad Integrada

- **Sin cuentas por defecto**: la primera entrada activa `/setup-admin` y bloquea permanentemente el formulario con `404` tras registrar el primer `ADMIN`.

- **Argon2 + JWT**: contraseñas hasheadas con Argon2 y sesiones con *access/refresh tokens*.

- **RBAC y Secreto Pre-Partido**: los mánagers solo editan su propio equipo y nunca pueden ver alineaciones rivales antes del partido.

- **Anti-Re-Simulación**: sello criptográfico **HMAC-SHA256** por partido y cadena verificable en toda la competición.

---

## 📃 Licencia

Este proyecto se distribuye bajo la licencia [MIT](LICENSE).
