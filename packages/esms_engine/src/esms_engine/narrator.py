"""Contextual multi-language NLG match narrator with professional sports journalism style."""

from __future__ import annotations

import random
import re
from dataclasses import dataclass

from esms_engine.models import EventType, Lane, PlayArchetype, ShotStyle, VarReason

DEFAULT_REFEREES: tuple[str, ...] = (
    "Soto Grado (España)",
    "Gil Manzano (España)",
    "Sánchez Martínez (España)",
    "Hernández Hernández (España)",
    "De Burgos Bengoetxea (España)",
    "Munuera Montero (España)",
    "Alberola Rojas (España)",
    "Mateu Lahoz (España)",
    "Ocón Arráiz (España)",
    "Ais Reig (España)",
    "González Fuertes (España)",
    "Pulido Santana (España)",
    "Figueroa Vázquez (España)",
    "Cordero Vega (España)",
)


def pick_referee_name(seed: int | None, match_id: str = "") -> str:
    """Select a deterministic match referee with federation label."""
    seed_val = seed if seed is not None else sum(ord(c) for c in (match_id or "0"))
    return DEFAULT_REFEREES[abs(int(seed_val)) % len(DEFAULT_REFEREES)]


def short_referee_name(referee: str | None) -> str:
    """Return clean short referee name suitable for in-play commentary."""
    if not referee:
        return "el colegiado"
    cleaned = re.sub(r"\s*\([^)]*\)\s*$", "", str(referee)).strip()
    return clean_display_name(cleaned) or "el colegiado"


@dataclass(frozen=True, slots=True)
class RefereeProfile:
    """Deterministic officiating temperament for realistic in-match intervention."""

    name: str
    short_name: str
    strictness: float  # card threshold offset: negative=strict (more cards), positive=lenient (center=0.0)
    advantage_bias: float  # multiplier for playing advantage (0.65 - 1.45)
    dialogue: float  # propensity for verbal warnings / managing captains
    style_label_es: str
    style_label_en: str


_REFEREE_PRESETS: dict[str, tuple[float, float, float, str, str]] = {
    "Soto Grado": (-0.01, 1.15, 1.15, "dialogante, deja jugar cuando hay ventaja", "communicative, favors advantage flow"),
    "Gil Manzano": (-0.025, 0.90, 0.85, "riguroso en los contactos y tarjetero", "strict on physical challenges"),
    "Sánchez Martínez": (-0.015, 1.05, 1.10, "firme pero partidario del ritmo fluido", "firm yet keen on match tempo"),
    "Hernández Hernández": (-0.02, 0.85, 0.90, "muy vigilante con los agarrones en área", "closely monitors box holding"),
    "De Burgos Bengoetxea": (0.01, 1.20, 1.25, "cercano con capitanes y banquillos", "communicative with captains"),
    "Munuera Montero": (0.005, 1.10, 1.15, "equilibrado en la ley de la ventaja", "balanced advantage management"),
    "Alberola Rojas": (0.02, 1.30, 1.20, "permisivo con los choques y muy fluido", "lenient, lets play flow"),
    "Mateu Lahoz": (0.00, 1.35, 1.35, "muy expresivo y amante de dar ley de ventaja", "expressive, champions advantage"),
    "Ocón Arráiz": (-0.01, 0.95, 1.00, "disciplinado en el control de la medular", "disciplined in midfield control"),
    "Ais Reig": (0.015, 1.05, 1.10, "conciliador antes de mostrar cartulinas", "uses verbal warnings first"),
    "González Fuertes": (-0.02, 0.90, 0.95, "severo con las protestas y entradas tarde", "strict on dissent and late tackles"),
    "Pulido Santana": (0.01, 1.15, 1.10, "de criterio continuista y pocas pausas", "keeps stoppages to a minimum"),
    "Figueroa Vázquez": (0.015, 1.00, 1.05, "sereno en el manejo disciplinario", "composed disciplinary touch"),
    "Cordero Vega": (0.01, 1.05, 1.00, "práctico para dar continuidad al juego", "practical continuity approach"),
}


def get_referee_profile(referee_name: str | None) -> RefereeProfile:
    """Resolve deterministic RefereeProfile preserving neutral league-wide card averages."""
    full = str(referee_name or "").strip() or DEFAULT_REFEREES[0]
    short = short_referee_name(full)
    preset = _REFEREE_PRESETS.get(short)
    if preset is not None:
        strictness, adv, dial, label_es, label_en = preset
    else:
        presets = list(_REFEREE_PRESETS.values())
        h = sum((idx + 1) * ord(ch) for idx, ch in enumerate(short)) % len(presets)
        strictness, adv, dial, label_es, label_en = presets[h]
    return RefereeProfile(
        name=full,
        short_name=short,
        strictness=strictness,
        advantage_bias=adv,
        dialogue=dial,
        style_label_es=label_es,
        style_label_en=label_en,
    )

_LANE_LABEL = {
    "es": {
        Lane.LEFT: "el costado izquierdo",
        Lane.CENTER: "el carril central",
        Lane.RIGHT: "la banda derecha",
    },
    "en": {
        Lane.LEFT: "the left flank",
        Lane.CENTER: "the central corridor",
        Lane.RIGHT: "the right flank",
    },
}

_TACTIC_LABEL = {
    "es": {
        "N": "equilibrio táctico (Normal)",
        "D": "bloque bajo y cerrojo defensivo (Defensiva)",
        "A": "asedio ofensivo con líneas adelantadas (Atacante)",
        "C": "repliegue intensivo y transición eléctrica (Contraataque)",
        "L": "juego directo y envíos en largo (Balón Largo)",
        "P": "fútbol asociativo de posesión y toque (Posesión)",
        "T": "planteamiento de oficio penalizado (4-4-2 T por indebida)",
    },
    "en": {
        "N": "balanced shape (Normal)",
        "D": "deep defensive block (Defensive)",
        "A": "all-out attacking pressure (Attacking)",
        "C": "compact block and vertical counterattack (Counter)",
        "L": "direct long-ball approach (Long Ball)",
        "P": "patient possession build-up (Passing)",
        "T": "default penalized 4-4-2 T shape (forfeited sheet)",
    },
}

_VAR_REASON_TEXT = {
    "es": {
        VarReason.OFFSIDE.value: "posición antirreglamentaria",
        VarReason.HANDBALL.value: "mano ofensiva punible",
        VarReason.ATTACKING_FOUL.value: "falta previa en ataque",
        VarReason.OUTSIDE_BOX.value: "infracción fuera del área",
        VarReason.SERIOUS_FOUL_PLAY.value: "entrada temeraria",
        VarReason.CONFIRMED.value: "decisión ratificada por TV",
    },
    "en": {
        VarReason.OFFSIDE.value: "offside in the build-up",
        VarReason.HANDBALL.value: "offensive handball",
        VarReason.ATTACKING_FOUL.value: "foul in the build-up",
        VarReason.OUTSIDE_BOX.value: "foul committed outside the box",
        VarReason.SERIOUS_FOUL_PLAY.value: "serious foul play",
        VarReason.CONFIRMED.value: "decision upheld",
    },
}

_ARCHETYPE_LABEL = {
    "es": {
        PlayArchetype.PATIENT_BUILDUP: "Construcción Asociativa",
        PlayArchetype.WING_OVERLOAD_CROSS: "Desborde y Centro",
        PlayArchetype.COUNTER_ATTACK: "Contraataque Vertical",
        PlayArchetype.DIRECT_LONG_BALL: "Juego Directo",
        PlayArchetype.HIGH_PRESS_TURNOVER: "Presión Alta",
        PlayArchetype.INDIVIDUAL_SLALOM: "Acción Individual",
        PlayArchetype.CORNER_SET_PIECE: "Saque de Esquina",
        PlayArchetype.DIRECT_FREE_KICK: "Falta Directa",
    },
    "en": {
        PlayArchetype.PATIENT_BUILDUP: "Patient Build-up",
        PlayArchetype.WING_OVERLOAD_CROSS: "Wing Cross",
        PlayArchetype.COUNTER_ATTACK: "Counterattack",
        PlayArchetype.DIRECT_LONG_BALL: "Long Ball",
        PlayArchetype.HIGH_PRESS_TURNOVER: "High Press Steal",
        PlayArchetype.INDIVIDUAL_SLALOM: "Solo Run",
        PlayArchetype.CORNER_SET_PIECE: "Corner Set Piece",
        PlayArchetype.DIRECT_FREE_KICK: "Direct Free Kick",
    },
}

_MESSAGES: dict[str, dict[EventType, list[str]]] = {
    "es": {
        EventType.KICKOFF: [
            "¡Rueda el esférico sobre el césped! Duelo entre {home_name} y {away_name}.",
            "¡Pitido inicial de {referee}! Arranca la contienda entre {home_name} y {away_name}.",
            "¡Comienza el partido! Mueve el balón {home_name} ante la presión de {away_name}.",
            "¡En marcha el encuentro! {home_name} y {away_name} ya miden fuerzas sobre el verde.",
            "¡Arranca el espectáculo!\n{referee} da la orden y mueve el balón {home_name}.",
            "¡Balón en movimiento!\nGran ambiente para medir a {home_name} frente a {away_name}.",
        ],
        EventType.ADDED_TIME: [
            "El cuarto árbitro muestra el luminoso: habrá {added} {added_word} de añadido.\n{added_detail}",
            "Cartelón arriba en la banda: se jugarán {added} {added_word} de prolongación.\n{added_detail}",
            "Entramos en el descuento: {referee} decreta {added} {added_word} más.\n{added_detail}",
            "Último esfuerzo en el césped: {referee} añade {added} {added_word} de prolongación.\n{added_detail}",
        ],
        EventType.HALF_TIME: [
            "¡Final de la primera mitad! {home_name} {hs}-{as_} {away_name} al descanso.",
            "¡Suena el silbato en el ecuador del choque! {home_name} {hs}-{as_} {away_name}.",
            "¡Descanso! {referee} señala vestuarios con {home_name} {hs}-{as_} {away_name}.",
        ],
        EventType.END_OF_REGULATION: [
            "¡Fin de los noventa minutos! Tablas ({home_name} {hs}-{as_} {away_name}); habrá prórroga.",
            "¡Termina el tiempo reglamentario con {home_name} {hs}-{as_} {away_name}! Toca prórroga.",
        ],
        EventType.FULL_TIME: [
            "¡Final del partido! {home_name} {hs}-{as_} {away_name} en el luminoso.",
            "¡Pitido definitivo de {referee}! Concluye el duelo: {home_name} {hs}-{as_} {away_name}.",
            "¡Se acabó el encuentro! Resultado final: {home_name} {hs}-{as_} {away_name}.",
        ],
        EventType.EXTRA_TIME_START: [
            "¡Arranca la prórroga ({phase_label}) con las piernas al límite!",
            "Comienza el tiempo suplementario ({phase_label}): todo aún por decidir.",
            "¡En marcha el tiempo extra ({phase_label})! Pulso de resistencia pura.",
        ],
        EventType.ET_HALF_TIME: [
            "Descanso de la prórroga (105'): {home_name} {hs}-{as_} {away_name}. Cambio de campo.",
        ],
        EventType.PENALTY_SHOOTOUT_START: [
            "¡Máxima tensión! El billete se decidirá desde el punto de penalti.",
            "¡Nervios de acero sobre el verde! Todo queda en manos de los once metros.",
        ],
        EventType.CORNER_KICK: [
            "¡Córner a favor de {team_name}!\n{secondary} sirve un envío cerrado al primer palo.\n{defender} se anticipa por arriba y despeja con firmeza.",
            "¡Saque de esquina para {team_name}!\nPone la pelota en juego {secondary} al corazón del área.\n{defender} gana la posición y aleja el peligro.",
        ],
        EventType.REBOUND_CHANCE: [
            "¡El balón queda muerto en el área pequeña!\n{primary} reacciona antes que nadie para cazar el rechace.",
            "¡El rebote queda suelto a escasos metros de puerta!\n{primary} ataca el balón dividido con determinación.",
            "¡Segunda jugada en el corazón del área!\n{primary} arma la pierna en décimas de segundo a bocajarro.",
            "¡Nadie acierta a despejar en el área chica!\n{primary} mete la puntera buscando el remate rápido.",
            "¡Balón suelto tras el rechace defensivo!\n{primary} huele sangre y se abalanza sobre el cuero.",
            "¡Oportunidad de oro en la segunda acción!\n{primary} llega antes que los centrales para rematar.",
        ],
        EventType.TACTICAL_PULSE: [
            "Pulso táctico en la medular: {team_name} adelanta líneas por {lane}.",
            "Minutos de tanteo: {team_name} mueve el cuero mientras {opp_name} bascula.",
            "{opp_name} junta sus líneas ante la insistencia de {team_name} por {lane}.",
            "Ritmo pausado en el centro del campo; {team_name} busca espacios por {lane}.",
            "{team_name} mastica la jugada con criterio ante el repliegue de {opp_name}.",
            "Duelo cerrado por la posesión; {team_name} intenta progresar por {lane}.",
            "Circulación paciente de {team_name}, que ensancha el campo hacia {lane}.",
            "Tramo de máxima concentración: {opp_name} cierra pasillos interiores con orden.",
            "Presión intensa en la zona ancha; {team_name} intenta girar el juego a {lane}.",
            "{team_name} gana metros con calma, obligando a {opp_name} a replegar en bloque.",
            "Fútbol de ajedrez sobre el verde: {team_name} busca filtrar entre líneas.",
            "Control posicional de {team_name}, buscando superioridades por {lane}.",
            "Se impone el rigor táctico: {opp_name} bascula con precisión ante cada pase.",
            "Fase de dominio territorial para {team_name}, que madura el ataque sin prisa.",
        ],
        EventType.ASSISTED_CHANCE: [
            "{secondary} toca de primeras para {primary}.\n{primary} gana la frontal con ventaja para armar el tiro.",
            "{secondary} profundiza por {lane} hacia {primary}.\n{primary} controla perfilado dentro del área.",
            "{secondary} filtra un pase preciso al desmarque de {primary}.\n{primary} rompe la zaga en carrera.",
            "{secondary} levanta la cabeza y mete un envío medido a {primary}.\n¡Recibe con ventaja en zona de remate!",
            "Gran visión de {secondary}, que encuentra a {primary} entre líneas.\nEl atacante se gira con clase hacia puerta.",
            "{secondary} acelera la jugada con una entrega tensa para {primary}.\nSe abre el hueco justo en el balcón del área.",
        ],
        EventType.SOLO_CHANCE: [
            "{primary} encara a su marcador por {lane}.\n¡Qué cambio de ritmo para dejarlo atrás!",
            "{primary} arranca con potencia hacia el área rival.\nSe perfila para buscar el disparo.",
            "Conducción vertical de {primary} rompiendo líneas por {lane}.\nEncuentra espacio para probar el golpeo.",
            "{primary} se gira con enorme elegancia y acelera en solitario.\nPisa zona de peligro buscando el ángulo.",
            "Arrancada eléctrica de {primary} dejando rivales atrás en {lane}.\nYa divisa portería con decisión.",
            "{primary} tira de descaro y se abre paso hacia la frontal.\nAcomoda el cuerpo para soltar el látigo.",
        ],
        EventType.TACKLE: [
            "¡{primary} llega a tiempo al cruce y arrebata el balón!\nLimpieza absoluta en la acción.",
            "¡Corte providencial de {primary} en la frontal!\nDesbarata la ocasión sin conceder falta.",
            "{primary} cierra el pasillo interior y frena el avance de {secondary}.",
            "{primary} mete el pie con precisión quirúrgica y recupera la posesión.",
            "¡Sobriedad defensiva de {primary}!\nSe interpone justo cuando {secondary} armaba la pierna.",
            "{primary} aguanta la finta y desarma limpiamente a {secondary}.",
            "¡Qué anticipación de {primary}!\nLee la intención de {secondary} y apaga el incendio.",
            "{primary} corrige con velocidad y se lleva el duelo limpio ante {secondary}.",
            "Impecable cobertura de {primary}, que frustra la internada de {secondary}.",
            "{primary} impone su jerarquía defensiva y corta de raíz el peligro.",
        ],
        EventType.SHOT_ON_TARGET: [
            "¡Latigazo seco de {primary}!\nEl balón viaja tenso entre los tres palos.",
            "¡{primary} arma la pierna y suelta un disparo envenenado a puerta!",
            "¡Remate firme de {primary} buscando la base del poste!",
            "{primary} conecta un golpeo violento que exige reflejos bajo palos.",
            "¡Trallazo bien dirigido de {primary} hacia la portería!",
            "{primary} saca un disparo colocado buscando sorprender a {keeper}.",
            "¡Golpeo tenso y con mucha intención de {primary} entre palos!",
            "{primary} no se lo piensa y ejecuta un remate certero hacia puerta.",
        ],
        EventType.SHOT_OFF_TARGET: [
            "¡Disparo alto de {primary} que se marcha por encima del larguero!",
            "¡{primary} cruza en exceso el remate y el balón lame la base del palo!",
            "{primary} prueba fortuna desde la frontal, pero el tiro se va desviado.",
            "{primary} ajusta demasiado al palo corto y el cuero sale junto a la madera.",
            "¡Menudo obús de {primary}!\n¡Hala, directo al tercer anfiteatro!",
            "{primary} manda el cuero hacia las vallas...\n¡Uy! Casi acierta a un fotógrafo!",
        ],
        EventType.SAVE: [
            "¡Buena mano de {primary} abajo para evitar el tanto!",
            "¡{primary} bloca en dos tiempos con muchísima seguridad!",
            "{primary} responde firme entre palos y despeja el peligro lejos del área.",
            "¡Estirada felina de {primary} junto al poste para frustrar a {secondary}!",
            "{primary} acierta la trayectoria del disparo y atrapa sin conceder rechace.",
            "¡Reflejos notables de {primary}!\nDespeja con los puños hacia la banda.",
            "¡Manopla providencial de {primary} para sostener a su equipo!",
            "{primary} se hace enorme bajo palos y neutraliza el intento de {secondary}.",
            "Seguridad total de {primary}, que amortigua el remate contra el pecho.",
        ],
        EventType.GOAL: [
            "¡{keeper} intenta volar, pero el cuero es inalcanzable!\n¡GOOOOOL de {team_name}! ¡Firma {primary}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            "¡Remate letal al fondo de las mallas!\n¡GOOOOOL de {primary} para {team_name}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            "¡Golpea en el poste y se cuela dentro!\n¡GOOOOOL de {primary}! ¡{keeper} no llega!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            "¡Batido {keeper} por completo en el golpeo!\n¡GOOOOOL de {team_name}! ¡Acierto pleno de {primary}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            "¡Definición de quilates donde no alcanza {keeper}!\n¡GOOOOOL de {primary} para {team_name}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            "¡La red estalla con el remate inapelable de {primary}!\n¡GOOOOOL de {team_name}! {keeper} solo pudo mirar.\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            "¡Precisión milimétrica en el golpeo de {primary}!\n¡GOOOOOL de {team_name}! Gran tanto sobre el verde.\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            "¡GOOOOOL de {team_name}! ¡La clavó {primary}!\n¡Bang! ¡Salió el pistolero y enloquece la grada!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
        ],
        EventType.OWN_GOAL: [
            "{primary} salta a despejar de cabeza...\n¡Mide mal el giro y remata contra su propia meta!\n¡GOOOOOL en propia puerta!\n{opp_manager} no se lo puede creer.\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            "¡Centro tenso de {secondary} al corazón del área pequeña!\n{primary} mete la bota en el cruce y desvía a su red.\n¡Infortunio terrible para {opp_name}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            "{primary} intenta ceder atrás hacia {keeper}...\n¡Golpea mordido y el cuero supera al guardameta!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
        ],
        EventType.GOAL_CANCELLED_VAR: [
            "¡El balón entra, pero calma!\n{referee} atiende el pinganillo y frena el festejo.\nVAR: ¡Gol ANULADO a {primary} por {reason}!",
            "¡Atención! {referee} acude a revisar al monitor.\nVAR: No sube el tanto de {primary} ({reason}).",
        ],
        EventType.FOUL: [
            "{primary} llega tarde al cruce y derriba a {victim} en {lane}.\nFalta clara para cortar el avance.",
            "{primary} agarra de la camiseta a {victim} en {lane}.\n{referee} detiene el juego al instante.",
            "{primary} mete la pierna a destiempo sobre {victim} en {lane}.\nInfracción señalada de inmediato.",
        ],
        EventType.WARNING: [
            "{referee} llama aparte a {primary} tras la falta.\nLe perdona la cartulina con una seria advertencia.",
            "{referee} frena el juego e ignora las protestas.\nAmonestación verbal a {primary}; respiro para {team_manager}.",
            "{referee} conversa con tono firme con {primary}.\nÚltimo aviso antes de echar mano al bolsillo.",
            "Se salva de la amarilla {primary} tras el aviso verbal de {referee}.",
        ],
        EventType.YELLOW_CARD: [
            "¡Tarjeta amarilla para {primary}!\n{referee} anota su dorsal tras la infracción.",
            "{referee} no lo duda y muestra la amonestación a {primary}.",
            "¡Cartulina amarilla para {primary}!\nAcumulaba avisos y {referee} aplica el reglamento.",
            "{referee} echa mano al bolsillo y enseña la amarilla a {primary}.",
        ],
        EventType.RED_CARD_2ND_YELLOW: [
            "¡Imprudencia grave de {primary} con amarilla previa!\n{referee} le enseña la segunda cartulina y se marcha expulsado.",
            "¡A la calle {primary}!\n{referee} le muestra la segunda amarilla; deja a {team_name} con diez.",
        ],
        EventType.RED_CARD_DIRECT: [
            "¡Entrada temeraria de {primary}!\n{referee} muestra TARJETA ROJA DIRECTA sin dudarlo.",
            "¡Roja directa para {primary}!\n{referee} castiga la acción violenta y {team_name} queda en inferioridad.",
        ],
        EventType.RED_CARD_VAR_UPGRADE: [
            "¡Ojo, {referee} acude al monitor de banda!\nVAR: Anula la amarilla y saca ROJA DIRECTA a {primary}.",
        ],
        EventType.PENALTY_AWARDED: [
            "¡PENALTI a favor de {team_name}!\n{referee} señala los once metros sin titubear.\n{primary} recoge el balón con máxima concentración.",
            "¡Derribo claro dentro del área!\n{referee} decreta pena máxima para {team_name}.\nAsume la responsabilidad {primary}.",
            "¡Pena máxima indiscutible para {team_name}!\n{referee} señala el punto fatídico entre protestas.\n{primary} acomoda el cuero con el estadio en vilo.",
            "¡Señala penalti {referee} a favor de {team_name}!\nMáxima tensión sobre el césped; {primary} tomará carrera.",
        ],
        EventType.PENALTY_CONFIRMED_VAR: [
            "VAR: ¡{referee} confirma la pena máxima tras consultar con la sala VOR!",
            "VAR: Revisión completada; {referee} ratifica el penalti sin dudas.",
        ],
        EventType.PENALTY_OVERTURNED_VAR: [
            "VAR: ¡Rectifica {referee}!\nAnula el penalti al comprobar {reason}.",
            "VAR: {referee} acude al monitor de banda.\nDeja sin efecto el penalti ({reason}).",
        ],
        EventType.PENALTY_SCORED: [
            "¡GOOOOOL de penalti de {primary}!\nEngaña por completo a {keeper} desde los once metros.\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            "¡No perdona desde el punto fatídico {primary}!\nZapatazo imparable junto al poste.\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            "¡Temple de acero de {primary} desde los once metros!\n{keeper} adivina el lado pero no alcanza el golpeo.\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            "¡A la escuadra el lanzamiento de penalti de {primary}!\nEjecución magistral para batir a {keeper}.\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
        ],
        EventType.PENALTY_SAVED: [
            "¡LO PARÓ {secondary}!\nAdivina el lado del lanzamiento y sostiene a su equipo.",
            "¡GIGANTE {secondary} en los once metros!\nEstirada prodigiosa para desviar el penalti.",
            "¡Vuela {secondary} para frustrar el penalti de {primary}!\nManopla salvadora que levanta a todo el banquillo.",
            "¡Qué lectura de {secondary} bajo palos!\nAdivina las intenciones de {primary} y ataja el penalti.",
        ],
        EventType.PENALTY_MISSED: [
            "¡FUERAAAAA!\n{primary} ajusta demasiado desde los once metros y perdona.",
            "¡A las nubes el penalti de {primary}!\nSe lamenta llevándose las manos a la cabeza.",
            "¡Perdona {primary} desde el punto fatídico!\nEl disparo se escapa rozando la cepa del poste.",
        ],
        EventType.INJURY: [
            "¡Saltan las alarmas en {team_name}!\n{primary} se tiende sobre el verde doliéndose y entran las asistencias.",
            "¡Contratiempo físico para {team_name}!\n{primary} pide el cambio con gestos evidentes de dolor.",
        ],
        EventType.SUBSTITUTION: [
            "Mueve el banquillo {team_name}: entra {primary} por {secondary}.\nEl recién ingresado ocupará la demarcación de {pos}.",
            "Relevo táctico en {team_name}: {primary} sustituye a {secondary}.\nPasará a actuar como {pos}.",
            "{primary} recibe las últimas órdenes y releva a {secondary}.\nAportará frescura en el rol de {pos}.",
            "Aplausos de la grada para {secondary}, que cede su sitio a {primary}.\nSe situará como {pos}.",
        ],
        EventType.GK_AUTO_REASSIGN: [
            "¡Emergencia en {team_name}!\nSin cambios de meta, {primary} se pone los guantes.",
        ],
        EventType.TACTIC_CHANGE: [
            "{team_manager} corrige la pizarra: {team_name} pasa a {tactic}.",
            "¡Órdenes desde la banda! {team_manager} cambia a {team_name} a {tactic}.",
            "{team_manager} modifica el dibujo: {team_name} jugará ahora {tactic}.",
            "{team_manager} reajusta a {team_name} al sistema {tactic}.\nNuevo plan: {tactic_label}.",
            "{team_manager} gesticula hacia sus capitanes para pasar a {tactic}.",
        ],
        EventType.POSITION_CHANGE: [
            "Reajuste posicional en {team_name}: {primary} pasa a jugar como {pos}.",
        ],
        EventType.PK_TAKER_CHANGE: [
            "Consigna desde el banquillo de {team_name}: {primary} lanzará los penaltis.",
        ],
        EventType.SHOOTOUT_KICK: [
            "Lanzamiento {round_num}: avanza {primary} ({team})... ¡{outcome}!\nTanda: {home_name} {ph}-{pa} {away_name} ...",
        ],
        EventType.SHOOTOUT_WON: [
            "¡FINAL DE LA TANDA! {team_name} se impone por {ph}-{pa} desde los once metros.",
        ],
        EventType.WOODWORK: [
            "¡AL PALOOOOO!\nEl remate de {primary} hace temblar la madera.\n{keeper} resopla aliviado viendo escapar el cuero.",
            "¡TRALLAZO AL LARGUERO DE {primary}!\nEl travesaño escupe un disparo envenenado.",
            "¡ESTREMECE LA MADERA {primary}!\nEl balón golpea la base del poste y sale despedido.",
            "¡A centímetros de la gloria {primary}!\nEl travesaño repele un latigazo lleno de veneno.",
        ],
        EventType.SHOT_BLOCKED: [
            "{primary} encuentra hueco y suelta el latigazo.\n¡Se interpone {defender} jugándose el físico!\nBloqueo decisivo para despejar la frontal.",
            "¡Taponazo providencial de {defender}!\nFrena el disparo de {primary} en la zona crítica.\nRespiran {keeper} y la zaga de {opp_name}.",
            "{primary} arma la pierna desde el borde del área.\n{defender} cierra la línea de tiro con temple.",
            "Muro defensivo de {defender} delante de {primary}.\nRechaza el disparo con el cuerpo evitando el apuro.",
            "{primary} busca el ángulo con un chut seco.\nAparece {defender} en cobertura y tapona a tiempo.",
        ],
        EventType.OFFSIDE: [
            "El pase filtrado de {secondary} busca a {primary}.\nArranca en carrera a la espalda de {defender}.\n¡Banderín arriba! {referee} señala fuera de juego.",
            "{primary} gana la espalda de la zaga con velocidad.\nEl asistente levanta el banderín por posición ilegal.\nBuena línea defensiva tirada por {defender}.",
            "{secondary} lanza al desmarque largo de {primary}.\n{referee} detiene el ataque: había salido adelantado.",
            "Tiró el desmarque milimétrico {primary} al pase de {secondary}.\nEl linier levanta el brazo; {defender} dio el paso justo.",
            "Incursión invalidada para {team_name}: {primary} partió adelantado.\n{referee} concede libre indirecto a {opp_name}.",
        ],
        EventType.ADVANTAGE_PLAYED: [
            "{defender} barre tarde sobre {initiator}.\n¡{referee} abre los brazos y grita: juegue!\nAplica la ley de la ventaja para {team_name}.",
            "Agarrón de {defender} para frenar a {progressor}.\n{referee} concede la ventaja con buen criterio.\n{team_name} mantiene el ritmo de su ataque.",
            "{defender} traba a destiempo en el arranque.\n{referee} señala ventaja y manda seguir la acción.\n{team_name} ya gana metros hacia campo rival.",
            "Falta clara de {defender}, pero el cuero sigue siendo de {team_name}.\nExcelente lectura de {referee} dando continuidad al juego.",
        ],
        EventType.KEEPER_SWEEPER: [
            "Envío peligroso de {secondary} a la espalda.\n¡Sale {primary} como un líbero fuera de su área!\nSe anticipa a {victim} y despeja de primeras.",
            "Balón al espacio buscando la carrera de {victim}.\nMuy atento {primary} con lectura adelantada.\nCorte limpio del meta lejos de sus palos.",
            "Pase en profundidad de {secondary} hacia {victim}.\n{primary} abandona su área con valentía y corta en seco.",
            "¡Qué reflejos tácticos de {primary}!\nLee el pase largo antes que {victim} y aleja el peligro.",
        ],
        EventType.SUB_BLOCKED: [
            "{team_manager} prepara la entrada de {primary}.\nEl cuarto árbitro frena el cambio en la banda.\n{team_name} ya agotó sus ventanas de sustitución.",
        ],
        EventType.AGG_CHANGE: [
            "{team_manager} ajusta el tono competitivo desde la banda.\nPide nueva intensidad a {team_name} en los duelos.",
        ],
        EventType.MANAGER_REACTION: [
            "Tensión en el área técnica: {team_manager} pide explicaciones.\n{referee} mantiene la calma y ordena reanudar.",
        ],
    },
    "en": {
        EventType.KICKOFF: [
            "Kickoff between {home_name} and {away_name}! {referee} gets us underway.",
        ],
        EventType.ADDED_TIME: [
            "The fourth official shows {added} minutes of stoppage time.\n{added_detail}",
        ],
        EventType.HALF_TIME: [
            "Half-time whistle: {home_name} {hs}-{as_} {away_name}.",
        ],
        EventType.END_OF_REGULATION: [
            "End of normal time (90'): {home_name} {hs}-{as_} {away_name}. Extra time awaits.",
        ],
        EventType.FULL_TIME: [
            "Full-time: {home_name} {hs}-{as_} {away_name}.",
        ],
        EventType.EXTRA_TIME_START: [
            "Extra time begins ({phase_label}).",
        ],
        EventType.ET_HALF_TIME: [
            "Extra-time interval (105'): {home_name} {hs}-{as_} {away_name}.",
        ],
        EventType.PENALTY_SHOOTOUT_START: [
            "Still level after extra time: penalty shootout underway!",
        ],
        EventType.CORNER_KICK: [
            "Corner kick for {team_name}!\n{secondary} swings it tightly toward the near post.\n{defender} rises first and clears the danger.",
        ],
        EventType.REBOUND_CHANCE: [
            "Loose ball in the six-yard box!\n{primary} pounces first on the rebound!",
        ],
        EventType.TACTICAL_PULSE: [
            "Tactical battle in midfield: {team_name} probes down {lane} while {opp_name} holds firm.",
        ],
        EventType.ASSISTED_CHANCE: [
            "{secondary} threads a crisp pass to {primary}.\n{primary} finds a pocket of space inside the area!",
        ],
        EventType.SOLO_CHANCE: [
            "Sharp solo drive by {primary} down {lane}.\nLeaves the marker trailing and looks to shoot!",
        ],
        EventType.TACKLE: [
            "Crucial recovery challenge by {primary} to snuff out the danger.",
        ],
        EventType.SHOT_ON_TARGET: [
            "{primary} unleashes a fierce strike right on target!",
        ],
        EventType.SHOT_OFF_TARGET: [
            "{primary} drills a powerful effort just past the upright!",
        ],
        EventType.SAVE: [
            "Smart low stop by {primary} between the posts!",
        ],
        EventType.GOAL: [
            "GOAL! {primary} finishes clinically for {team_name}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
        ],
        EventType.OWN_GOAL: [
            "OWN GOAL!! {primary} misjudges the clearance into his own net!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
        ],
        EventType.GOAL_CANCELLED_VAR: [
            "VAR: Goal by {primary} DISALLOWED by {referee} ({reason}).",
        ],
        EventType.FOUL: [
            "{primary} catches {victim} late in {lane}.\nFree kick awarded immediately.",
        ],
        EventType.WARNING: [
            "{referee} issues a stern verbal warning to {primary}.",
        ],
        EventType.YELLOW_CARD: [
            "{referee} reaches into the pocket!\nYellow card shown to {primary} (+{dp} DP).",
        ],
        EventType.RED_CARD_2ND_YELLOW: [
            "Second yellow card!\n{referee} sends {primary} off (+{dp} DP).",
        ],
        EventType.RED_CARD_DIRECT: [
            "Straight RED card for {primary}!\n{referee} shows no hesitation (+{dp} DP).",
        ],
        EventType.RED_CARD_VAR_UPGRADE: [
            "VAR: {referee} upgrades {primary}'s yellow card to a straight RED!",
        ],
        EventType.PENALTY_AWARDED: [
            "PENALTY to {team_name}! {referee} points to the spot.\n{primary} steps up.",
        ],
        EventType.PENALTY_CONFIRMED_VAR: [
            "VAR: Penalty kick confirmed by {referee}.",
        ],
        EventType.PENALTY_OVERTURNED_VAR: [
            "VAR: Penalty overturned by {referee} ({reason}).",
        ],
        EventType.PENALTY_SCORED: [
            "Penalty SCORED by {primary} for {team_name}!\n{home_name} {hs}-{as_} {away_name} ...",
        ],
        EventType.PENALTY_SAVED: [
            "Penalty SAVED heroically by {secondary}!",
        ],
        EventType.PENALTY_MISSED: [
            "{primary} sends the penalty kick wide of the target!",
        ],
        EventType.INJURY: [
            "{primary} ({team_name}) goes down injured and needs treatment.",
        ],
        EventType.SUBSTITUTION: [
            "{primary} replaces {secondary} for {team_name}.\nWill slot into {pos}.",
        ],
        EventType.GK_AUTO_REASSIGN: [
            "No keeper sub left for {team_name}:\n{primary} takes the gloves in goal.",
        ],
        EventType.TACTIC_CHANGE: [
            "{team_manager} signals from the touchline: {team_name} switches to {tactic} ({tactic_label}).",
        ],
        EventType.POSITION_CHANGE: [
            "{team_name} shifts {primary} into the {pos} role.",
        ],
        EventType.PK_TAKER_CHANGE: [
            "{team_name} nominates {primary} as penalty taker.",
        ],
        EventType.SHOOTOUT_KICK: [
            "Kick {round_num}: {primary} ({team}): {outcome}!\n{home_name} {ph}-{pa} {away_name} ...",
        ],
        EventType.SHOOTOUT_WON: [
            "{team_name} wins the penalty shootout ({ph}-{pa})!",
        ],
        EventType.WOODWORK: [
            "OFF THE WOODWORK! {primary}'s fierce strike rattles the frame!\n{keeper} breathes a sigh of relief.",
        ],
        EventType.SHOT_BLOCKED: [
            "{primary} lets fly from distance.\nBrave block by {defender} inside the area!",
        ],
        EventType.OFFSIDE: [
            "{secondary} slips a through ball to {primary}.\nFlag goes up! {referee} calls offside against {team_name}.",
        ],
        EventType.ADVANTAGE_PLAYED: [
            "{defender} clips {initiator} on the break.\n{referee} waves play on — advantage to {team_name}!",
        ],
        EventType.KEEPER_SWEEPER: [
            "Long ball toward {victim}.\nKeeper {primary} races out like a sweeper and clears cleanly!",
        ],
        EventType.SUB_BLOCKED: [
            "{team_manager} tries to send on {primary}, but the fourth official blocks it.\n{team_name} has no substitution windows left.",
        ],
        EventType.AGG_CHANGE: [
            "{team_manager} signals from the touchline to adjust pressing intensity.",
        ],
        EventType.MANAGER_REACTION: [
            "{team_manager} protests furiously on the touchline!\n{referee} asks for calm before play resumes.",
        ],
    },
}

_ARCHETYPE_CHANCE_TEMPLATES: dict[str, dict[PlayArchetype, list[str]]] = {
    "es": {
        PlayArchetype.PATIENT_BUILDUP: [
            "{initiator} sale con criterio y juega en corto con {progressor}.\n{progressor} filtra entre líneas sobre {secondary}.\n{secondary} habilita de primeras a {primary} en la frontal.",
            "{secondary} pausa la acción y levanta la mirada.\nEnvía un pase preciso con el exterior hacia {primary}.\n¡El asistente no levanta la bandera y {primary} pisa el área!",
            "{initiator} toca de cara para {progressor}.\n{progressor} gira y encuentra a {secondary} entre centrales.\n{secondary} cede al desmarque de {primary} en zona de peligro.",
            "{progressor} combina al primer toque con {secondary}.\n¡La defensa de {opp_name} bascula tarde!\n{primary} recibe con ventaja en el balcón del área.",
            "{initiator} supera la primera línea y conecta con {secondary}.\n{secondary} asiste de espaldas para la llegada de {primary}.\n¡El atacante controla perfilado hacia puerta!",
            "{initiator} temporiza en la medular y cambia hacia {progressor}.\n{progressor} atrae a dos rivales y suelta sobre {secondary}.\n{secondary} filtra un balón tenso al espacio.\n{primary} traza la diagonal justa para quedar frente al marco.",
            "{team_name} madura la jugada con pases pacientes en {lane}.\n{progressor} acelera de golpe con una pared con {secondary}.\n¡Se abre una grieta en la zaga!\n{primary} controla dentro del área con todo a favor.",
            "Triangulación exquisita de {team_name} en la zona de tres cuartos.\n{progressor} rompe líneas buscando el apoyo de {secondary}.\n{secondary} deja de cara para la llegada franca de {primary}.",
            "{initiator} organiza con temple y encuentra a {progressor} libre.\nCambio de ritmo súbito sobre {secondary}, que filtra el último pase.\n{primary} ataca el espacio con ventaja sobre {defender}.",
            "Posesión coral de {team_name} moviendo de lado a lado a {opp_name}.\n{secondary} detecta la ruptura diagonal de {primary}.\n¡Control orientado perfecto ya dentro del área!",
            "{secondary} y {primary} tiran una pared rápida en la frontal.\n{defender} pisa un charco y resbala en el peor momento.\n¡Se queda con espacio {primary} para buscar el golpeo!",
        ],
        PlayArchetype.WING_OVERLOAD_CROSS: [
            "{initiator} cambia el juego hacia {lane} buscando el desdoble.\n{secondary} supera a {defender} y pone un centro medido al área.\n{primary} ataca el punto de penalti.",
            "{secondary} gana la línea de fondo por {lane}.\nSirve un balón tenso al corazón del área.\n{primary} llega lanzado desde segunda línea.",
            "{initiator} abre largo hacia {lane} buscando superioridad.\n{progressor} dobla por fuera y habilita a {secondary}.\nCentro tenso al área donde irrumpe {primary}.",
            "Amplitud máxima de {team_name} volcando el ataque hacia {lane}.\n{secondary} amaga ante {defender} y cuelga un balón con rosca.\n{primary} ataca el segundo palo con decisión.",
            "{progressor} profundiza para el desmarque de {secondary} en {lane}.\nEnvío preciso al área chica donde aparece libre {primary}.",
        ],
        PlayArchetype.COUNTER_ATTACK: [
            "{initiator} roba atrás y lanza rápido sobre {progressor}.\n{progressor} gana metros y abre hacia {secondary} por {lane}.\n{secondary} filtra al espacio para la carrera de {primary}.",
            "¡Transición eléctrica de {team_name}!\n{secondary} ve la ruptura de {primary} a la espalda de {defender}.\nEl delantero gana en velocidad y pisa área rival.",
            "¡Contragolpe vertiginoso de {team_name} en tres toques!\n{initiator} lanza por encima de la zaga hacia {lane}.\n{primary} ya atacaba la espalda de {defender} en carrera.",
            "{progressor} sale con potencia desde campo propio.\nDescarga a la carrera de {secondary} por {lane}.\n{secondary} habilita a {primary} con la zaga descolocada.",
            "¡Despliegue fulgurante de {team_name} tras recuperación!\n{secondary} conduce la contra y encuentra a {primary} solo.\n¡Tiene metros por delante para buscar el disparo!",
            "{initiator} anticipa el pase rival y activa la contra.\n{progressor} cruza la medular en tres zancadas por {lane}.\nCede en ventaja para {secondary}, que ve solo a {primary}.\n¡Superioridad clara de {team_name} en el balcón del área!",
            "¡Sale como una exhalación {team_name} tras el robo de {initiator}!\n{secondary} acelera por {lane} con campo abierto.\nPasa al hueco para {primary}, que deja clavado a {defender}.",
            "Latigazo a la contra con el sello de {team_name}.\n{progressor} rompe la presión y lanza la carrera de {secondary}.\nEntrega medida hacia {primary} en la corona del área.",
        ],
        PlayArchetype.DIRECT_LONG_BALL: [
            "{initiator} lanza un envío largo de cuarenta metros hacia {lane}.\n{secondary} gana por alto a {defender} y la peina de cara.\n{primary} recoge el cuero perfilado hacia puerta.",
            "Balón frontal de {initiator} buscando romper a {opp_name}.\n{secondary} descarga de espaldas en la frontal.\n{primary} ya prepara la pierna para el remate.",
            "{initiator} salta líneas con un pase largo muy preciso.\n{secondary} prolonga el vuelo en la zona ancha.\n{primary} gana la segunda jugada y encara el área.",
            "Envío directo de {initiator} a la espalda de los centrales.\n{secondary} amortigua ante {defender} y deja franco a {primary}.\n¡Ocasión franca desde la media luna!",
            "Desplazamiento milimétrico en largo de {initiator} hacia {lane}.\n{secondary} baja el esférico con el pecho y asiste a {primary}.\n¡Peligro inminente en las inmediaciones del área!",
            "{initiator} golpea largo buscando la ventaja aérea de {secondary}.\nProlongación inteligente hacia la irrupción de {primary}.",
        ],
        PlayArchetype.HIGH_PRESS_TURNOVER: [
            "{initiator} aprieta a {defender} en la salida de balón.\n{secondary} anticipa la entrega y roba en tres cuartos.\nCede rápido sobre {primary} ante una zaga abierta.",
            "¡Error comprometido de {defender} ante el acoso de {secondary}!\nEse fallo deja vendido al bloque de {opp_name}.\n{primary} caza el balón suelto y ataca la frontal.",
            "{initiator} lidera la presión alta sobre la salida rival.\n{secondary} fuerza la pérdida en zona peligrosa.\n{primary} recibe sin oposición en el borde del área.",
            "¡Robo agresivo de {secondary} en campo contrario!\n{opp_name} queda mal escalonado atrás.\n{primary} aprovecha el espacio y arma el disparo.",
            "Asfixia total de {team_name} en la salida de balón.\n{initiator} cierra líneas de pase y {secondary} muerde a {defender}.\nEl balón cae en bandeja para {primary} en zona de peligro.",
            "¡Recuperación de oro tras pérdida en campo de {opp_name}!\n{secondary} intercepta el pase comprometido de {defender}.\nSirve al instante para la llegada de {primary}.",
        ],
        PlayArchetype.INDIVIDUAL_SLALOM: [
            "{primary} recibe de {initiator} en {lane} ante {defender}.\nAmaga hacia fuera, recorta hacia dentro y se zafa con clase.\n¡Gana ventaja dentro del área para disparar!",
            "{primary} arranca en conducción desde {lane}.\nDeja atrás a {defender} con un control orientado eléctrico.\nSe perfila en la frontal buscando hueco.",
            "{primary} pide el balón pegado a la banda y encara a {defender}.\nAcelera en tres zancadas y se planta en el vértice del área.",
            "{primary} dibuja un quiebro seco ante {defender} en {lane}.\nEl zaguero queda clavado y {primary} busca el ángulo.",
            "{primary} cambia de ritmo a lo Cruyff en el mano a mano.\nSupera a {defender} por {lane} y prepara el golpeo.",
            "{primary} recibe en {lane} y encara a {defender}...\n¡Y le hace la 'cola de vaca'!\n¡Increíble maniobra en una baldosa para entrar al área!",
        ],
        PlayArchetype.CORNER_SET_PIECE: [
            "¡Saque de esquina para {team_name} desde {lane}!\n{secondary} pone un envío cerrado al primer palo.\n{primary} rompe la marca de {defender} buscando el remate.",
            "¡Córner con veneno botado por {secondary}!\nEl balón cae llovido al corazón del área pequeña.\n{primary} se eleva con potencia por encima de {defender}.",
            "¡Botará el saque de esquina {secondary}!\nEnvío abierto al punto de penalti para {primary}.\nGana la posición delante de {defender}.",
            "¡Balón parado peligroso para {team_name}!\n{secondary} busca el segundo palo con rosca cerrada.\n¡{primary} entra con todo desde atrás!",
            "Pizarra de estrategia en el córner para {team_name}.\n{secondary} dibuja una parábola tensa al área chica.\n{primary} se despega de {defender} listo para cabecear.",
            "Lanza el saque de esquina {secondary} con muchísima rosca.\n{primary} ataca el primer poste adelantándose a {defender}.",
        ],
        PlayArchetype.DIRECT_FREE_KICK: [
            "¡Libre directo peligroso para {team_name} en la frontal!\n{referee} ordena con espray la distancia de la barrera.\n{primary} toma carrera estudiando el palo largo.",
            "¡Ocasión a balón parado tras la falta de {defender}!\n{referee} hace sonar el silbato y da la orden.\n{primary} mide los pasos sobre la muralla.",
            "Falta muy bien situada para {team_name} en la media luna.\n{primary} se perfila con determinación para golpear directo.",
            "Silencio expectante en la grada ante el libre directo.\n{primary} fija la mirada en la escuadra sobre la barrera.\n{keeper} ordena a gritos la colocación del muro.",
            "¡Posición ideal para especialistas a balón parado!\n{primary} acomoda el cuero y toma impulso decidido.",
        ],
    },
    "en": {
        PlayArchetype.PATIENT_BUILDUP: [
            "{initiator} plays cleanly out to {progressor}.\n{progressor} finds {secondary} between the lines.\n{secondary} slips {primary} into shooting space!",
        ],
        PlayArchetype.WING_OVERLOAD_CROSS: [
            "{initiator} switches play to {lane}.\n{secondary} beats {defender} and whips in a cross!\n{primary} attacks the near post!",
        ],
        PlayArchetype.COUNTER_ATTACK: [
            "{initiator} wins the ball deep and sparks the break!\n{secondary} sprints down {lane} and slides {primary} through behind {defender}!",
        ],
        PlayArchetype.DIRECT_LONG_BALL: [
            "{initiator} launches a long ball toward {lane}.\n{secondary} nods it down over {defender} into {primary}'s path!",
        ],
        PlayArchetype.HIGH_PRESS_TURNOVER: [
            "{initiator} leads the high press as {secondary} forces {defender} into a turnover!\n{primary} drives toward the box!",
        ],
        PlayArchetype.INDIVIDUAL_SLALOM: [
            "{primary} takes it from {initiator} in {lane}.\nSkips past {defender} with quick feet and lines up a shot!",
        ],
        PlayArchetype.CORNER_SET_PIECE: [
            "Corner kick for {team_name}!\n{secondary} whips it toward {primary} ahead of {defender}!",
        ],
        PlayArchetype.DIRECT_FREE_KICK: [
            "Danger! Direct free kick for {team_name}!\n{primary} lines up the strike over the wall!",
        ],
    },
}

_WING_CROSS_AERIAL_TEMPLATES: dict[str, list[str]] = {
    "es": [
        "{initiator} cambia de orientación hacia {lane}.\n{secondary} supera a {defender} y cuelga un centro medido.\n{primary} busca el remate por alto en el área.",
        "{secondary} levanta la vista desde {lane}.\nEnvía un centro templado al segundo palo.\n{primary} gana el salto por delante de {defender}.",
        "{progressor} abre hacia la carrera de {secondary} en {lane}.\nCentro llovido al punto de penalti.\n{primary} se eleva buscando conectar de primeras.",
        "{secondary} recorta a {defender} en {lane}.\nLevanta un balón cerrado al corazón del área chica.\n¡{primary} entra con potencia por arriba!",
    ],
    "en": [
        "{initiator} switches wide to {lane}.\n{secondary} whips a lofted cross past {defender}.\n{primary} rises for the header in the box!",
    ],
}

_WING_CROSS_LOW_TEMPLATES: dict[str, list[str]] = {
    "es": [
        "{progressor} profundiza por {lane} para {secondary}.\n{secondary} gana la línea de fondo y sirve el pase atrás.\n{primary} llega franco en el punto de penalti.",
        "{secondary} acelera por {lane} y quiebra a {defender}.\nMete un centro raso y tenso al área pequeña.\n{primary} ataca el envío al primer toque.",
        "{initiator} habilita la subida de {secondary} por {lane}.\nPase de la muerte hacia la llegada de {primary}.\n¡Acomoda el cuerpo en la frontal!",
        "{secondary} desborda con velocidad por {lane}.\nPone un balón raso entre centrales y portero.\n¡{primary} aparece solo para golpear!",
    ],
    "en": [
        "{progressor} releases {secondary} down {lane}.\n{secondary} reaches the byline and cuts it back.\n{primary} arrives right on cue!",
    ],
}

_ARCHETYPE_TACKLE_TEMPLATES: dict[str, dict[PlayArchetype, list[str]]] = {
    "es": {
        PlayArchetype.WING_OVERLOAD_CROSS: [
            "¡{primary} se lanza en plancha y despeja el centro!\nSe ha jugado el físico en el área.",
            "{primary} llega rápido al primer palo y corta ante {secondary}.",
            "{primary} lee la trayectoria del centro y aleja el peligro.",
        ],
        PlayArchetype.CORNER_SET_PIECE: [
            "{primary} se anticipa por arriba a {secondary} y despeja firme.",
            "{primary} impone su ley en el área pequeña y rechaza.",
            "¡Potente despeje de cabeza de {primary} ante el acoso rival!",
        ],
        PlayArchetype.DIRECT_LONG_BALL: [
            "{primary} gana el duelo aéreo en la segunda jugada ante {secondary}.",
            "{primary} cierra la caída del balón largo y aleja el peligro.",
            "{primary} despeja con un verdadero cirio. ¡Esa va a caer con nieve!",
        ],
        PlayArchetype.PATIENT_BUILDUP: [
            "{primary} se anticipa entre líneas delante de {secondary}.\n¡Qué lectura táctica!",
            "{primary} cierra el pasillo interior justo a tiempo e intercepta.",
            "{primary} mete la punta de la bota y corta la pared rival.",
        ],
        PlayArchetype.COUNTER_ATTACK: [
            "{primary} repliega veloz y mete la planta del pie ante {secondary}.\n¡Clínic defensivo en campo abierto!",
            "{primary} frena en seco el contragolpe con un cruce providencial.",
            "{primary} aguanta la carrera de {secondary} y recupera limpiamente.",
        ],
        PlayArchetype.HIGH_PRESS_TURNOVER: [
            "{primary} acude al auxilio defensivo frente a {secondary}.\nDespeja con solvencia lejos del peligro.",
            "{primary} rectifica rápido y cierra el paso a {secondary}.",
        ],
        PlayArchetype.INDIVIDUAL_SLALOM: [
            "{primary} aguanta de pie sin caer en la finta de {secondary}.\nLe arrebata el balón con temple.",
            "{primary} tapa la diagonal de {secondary} y sale jugando limpio.",
            "{primary} llega en cobertura y desarma a {secondary} sin falta.",
        ],
        PlayArchetype.DIRECT_FREE_KICK: [
            "¡La barrera liderada por {primary} salta a tiempo y bloquea!",
        ],
    },
    "en": {
        PlayArchetype.WING_OVERLOAD_CROSS: [
            "Commanding clearance by {primary} ahead of {secondary}!",
        ],
        PlayArchetype.CORNER_SET_PIECE: [
            "Strong clearing header by {primary} ahead of {secondary}!",
        ],
        PlayArchetype.DIRECT_LONG_BALL: [
            "{primary} wins the key aerial duel before {secondary} can strike!",
        ],
        PlayArchetype.PATIENT_BUILDUP: [
            "Razor-sharp interception by {primary}, cutting out the pass for {secondary}!",
        ],
        PlayArchetype.COUNTER_ATTACK: [
            "Last-ditch recovery tackle by {primary} to shut down {secondary}!",
        ],
        PlayArchetype.HIGH_PRESS_TURNOVER: [
            "Crucial recovery challenge by {primary} ahead of {secondary}!",
        ],
        PlayArchetype.INDIVIDUAL_SLALOM: [
            "Composed defending by {primary}, standing tall to dispossess {secondary}!",
        ],
        PlayArchetype.DIRECT_FREE_KICK: [
            "The defensive wall led by {primary} blocks the free kick!",
        ],
    },
}

_TACKLE_CORNER_TEMPLATES: dict[str, list[str]] = {
    "es": [
        "{primary} se tira a ras de suelo ante {secondary}.\nToca el balón y lo envía a saque de esquina.",
        "Corte al límite de {primary} sobre {secondary}.\nEl cuero sale por la línea de fondo. ¡Córner!",
        "{primary} tapona la bota de {secondary} en el último instante.\n¡Será saque de esquina!",
    ],
    "en": [
        "{primary} slides in on {secondary} and deflects the ball behind for a corner!",
    ],
}

_TACKLE_CORNER_AERIAL_TEMPLATES: dict[str, list[str]] = {
    "es": [
        "{primary} salta con todo delante de {secondary} y peina atrás.\nDespeje forzado a saque de esquina.",
        "{primary} desvía de cabeza justo ante la entrada de {secondary}.\nEl balón se marcha por la línea de fondo. ¡Córner!",
    ],
    "en": [
        "{primary} rises ahead of {secondary} and flicks the cross behind for a corner!",
    ],
}

_PLAY_ON_TACKLE_TEMPLATES: dict[str, list[str]] = {
    "es": [
        "{primary} va al suelo con contundencia ante {secondary}.\n{referee} estaba encima y no aprecia falta. ¡Sigan!",
        "{primary} sale al corte y choca hombro con hombro ante {secondary}.\n{referee} deja seguir el juego entre protestas.",
        "{primary} mete el cuerpo con dureza en la frontal sobre {secondary}.\n{referee} indica que no hubo nada punible.",
    ],
    "en": [
        "{primary} wins a fierce challenge on {secondary}!\n{referee} was right on top of it and waves play on!",
    ],
}

_PLAY_ON_AERIAL_TEMPLATES: dict[str, list[str]] = {
    "es": [
        "{primary} choca con el hombro en el salto ante {secondary}.\nReclama penalti el atacante, pero {referee} dice que sigan.",
        "Duelo aéreo intenso entre {primary} y {secondary} en el área.\nCae el atacante en el forcejeo, pero {referee} deja seguir.",
        "{primary} desplaza con el cuerpo en la pugna arriba a {secondary}.\nProtesta la grada... {referee} considera carga legal.",
    ],
    "en": [
        "Fierce aerial tussle between {primary} and {secondary}!\n{referee} waves away the appeals and lets play continue.",
    ],
}

_SHOT_STYLE_TEMPLATES: dict[str, dict[EventType, dict[ShotStyle, list[str]]]] = {
    "es": {
        EventType.SHOT_ON_TARGET: {
            ShotStyle.HEADER: [
                "¡Cabezazo picado de {primary}!\nEl balón busca la base del poste.",
                "¡Testarazo imperial de {primary} entre los centrales!\nVa directo entre los tres palos.",
                "{primary} cabecea con potencia buscando el palo largo.",
                "Remate de cabeza muy colocado de {primary} hacia el ángulo.",
            ],
            ShotStyle.VOLLEY: [
                "¡Menudo obús de volea de {primary}!\nEl balón sale disparado hacia la portería.",
                "{primary} empalma el centro de primeras sin dejarla caer.",
                "¡Remate acrobático de {primary} a media altura!\nExige al máximo a {keeper}.",
                "¡{primary} caza la volea con un toque seco entre palos!",
                "¡{primary} se saca una tijera espectacular en el aire!\n¡Qué plasticidad de remate!",
            ],
            ShotStyle.LOW_DRIVE: [
                "{primary} suelta un disparo seco con el exterior del pie.\nEl balón vuela raso hacia el poste.",
                "¡Zurdazo cruzado a ras de hierba de {primary}!",
                "¡Chut tenso y abajo de {primary} buscando la cepa del palo!",
                "{primary} arma rápido la pierna y golpea raso entre palos.",
                "Disparo seco desde la frontal de {primary} a media altura.",
            ],
            ShotStyle.CURLED: [
                "¡Golpeo con mucha rosca de {primary} al palo largo!",
                "{primary} busca la escuadra con un envío envenenado de rosca.",
                "¡Disparo colocado de {primary} dibujando una curva perfecta!",
                "¡Uau, {primary} ejecuta la 'folha seca'!\nMira cómo cae buscando la escuadra.",
            ],
            ShotStyle.ONE_ON_ONE: [
                "¡Sólo le queda {keeper}!\n{primary} amaga el disparo y define colocado abajo.",
                "¡Mano a mano frente a {keeper}!\n{primary} pica el balón con suavidad por encima.",
                "{primary} encara la salida de {keeper} y busca el palo largo.",
                "¡Duelo directo con {keeper}!\n{primary} chuta ajustado a la cepa del poste.",
            ],
            ShotStyle.FREE_KICK: [
                "¡Zapatazo de libre directo de {primary}!\nSupera la barrera hacia el ángulo superior.",
                "{primary} coloca la rosca por encima de la muralla a puerta.",
                "¡Lanzamiento tenso de {primary} buscando el palo del portero!",
            ],
            ShotStyle.REBOUND: [
                "¡Remate relámpago de {primary} sobre el balón suelto!",
                "{primary} empuja el rechace de primeras dentro del área chica.",
                "¡Zarpazo a bocajarro de {primary} tras el balón dividido!",
            ],
        },
        EventType.SHOT_OFF_TARGET: {
            ShotStyle.HEADER: [
                "El testarazo en plancha de {primary} sale lamiendo el larguero.",
                "{primary} salta con potencia, pero cabecea alto.",
                "Cabezazo cruzado de {primary} que se pierde cerca del poste.",
                "{primary} no acierta a dirigir el remate entre los palos.",
            ],
            ShotStyle.VOLLEY: [
                "¡Volea violenta de {primary} que se marcha desviada!",
                "No logra empalmar limpio {primary} y la pelota sale alta.",
                "¡Tijera de {primary} que roza el palo exterior!\n¡Estuvo a milímetros!",
                "¡Menudo obús de {primary}!\n¡Hala, directo al tercer anfiteatro!",
                "{primary} empalma hacia las vallas...\n¡Casi le da a un pobre fotógrafo!",
            ],
            ShotStyle.LOW_DRIVE: [
                "¡Al palo!\nEl latigazo raso de {primary} supera a {keeper} pero golpea la madera.",
                "El tiro cruzado de {primary} roza el lateral exterior de la red.",
                "¡{primary} dispara fortísimo de primeras!\nEl balón sale a centímetros del poste; {keeper} respira.",
                "{primary} cruza en exceso desde la frontal y sale fuera.",
                "¡Disparo duro de {primary} que se escapa por línea de fondo!",
            ],
            ShotStyle.CURLED: [
                "{primary} busca la escuadra con rosca...\n¡El efecto abre demasiado el tiro y sale por encima!",
                "¡Fuera por milímetros!\nLa rosca de {primary} lame el poste exterior y se pierde.",
                "Disparo combado de {primary} que no logra bajar a tiempo.",
                "{primary} intenta sorprender desde el vértice, pero se va ancho.",
            ],
            ShotStyle.ONE_ON_ONE: [
                "{primary} intenta una vaselina sobre {keeper}...\nSe eleva demasiado y cae sobre el techo de la red.",
                "¡Perdona {primary} en el mano a mano!\nCruza demasiado ante la salida de {keeper}.",
                "{primary} se escora en la definición y chuta al lateral de la red.",
            ],
            ShotStyle.FREE_KICK: [
                "¡Al larguero el libre directo!\nLa falta de {primary} se estrella con violencia en el travesaño.",
                "El lanzamiento de falta de {primary} roza la barrera y sale alto.",
                "{primary} supera el muro pero su rosca no baja a tiempo.",
            ],
            ShotStyle.REBOUND: [
                "¡Caza el rechace {primary} en el área!\nLe pega mordido y se marcha por encima del larguero.",
                "{primary} remata forzado el balón suelto a las nubes.",
                "¡Qué ocasión desperdiciada!\n{primary} empuja el rechace fuera con la puntera.",
            ],
        },
        EventType.SAVE: {
            ShotStyle.HEADER: [
                "¡{primary} mete la mano sobre la línea y desvía con las yemas!\nParadón de enormes reflejos.",
                "¡Reflejos felinos de {primary}!\nRepele el testarazo a quemarropa de {secondary}.",
                "{primary} atenaza el cabezazo en dos tiempos con firmeza.",
                "¡Vuela {primary} junto al travesaño para embolsar el remate!",
            ],
            ShotStyle.VOLLEY: [
                "¡Se saca el obús de encima {primary} como puede!\nPoco ortodoxo, pero despeja lejos.",
                "{primary} mete los puños con autoridad y aleja el peligro.",
                "¡Buena mano arriba de {primary}!\nDesvía la volea hacia un lateral seguro.",
                "{primary} contiene el cañonazo y bloca en el segundo tiempo.",
            ],
            ShotStyle.LOW_DRIVE: [
                "¡{primary} baja en décimas de segundo junto al poste!\nAtaja abajo con seguridad.",
                "¡Qué pie salvador saca {primary} abajo ante {secondary}!",
                "{primary} acierta el lado y atrapa el disparo raso.",
                "Bien colocado {primary} para embolsar sin conceder opciones.",
                "{primary} intercepta abajo y despeja rápido hacia la banda.",
            ],
            ShotStyle.CURLED: [
                "¡{primary} vuela a la escuadra y saca una manopla antológica!",
                "{primary} lee la rosca con aplomo y bloca con seguridad.",
                "¡Estirada plástica de {primary} para neutralizar la curva!",
                "Atenta lectura de {primary}, que detiene la rosca en el aire.",
            ],
            ShotStyle.ONE_ON_ONE: [
                "¡Gigante {primary} en el mano a mano!\nAchica el ángulo y tapa con el pecho.",
                "{primary} aguanta de pie hasta el límite y desvía con el pie.",
                "¡Valiente salida de {primary}!\nSe queda con el cuero en los pies de {secondary}.",
                "{primary} cierra la puerta y aborta el mano a mano.",
            ],
            ShotStyle.FREE_KICK: [
                "¡{primary} vuela al palo largo y bloca el libre directo!",
                "{primary} despeja de puños la falta por encima de su barrera.",
            ],
            ShotStyle.REBOUND: [
                "¡Doble milagro bajo palos de {primary}!\nSe rehace del suelo y atrapa el segundo remate.",
                "{primary} responde con reflejos puros y bloca a bocajarro.",
            ],
        },
        EventType.GOAL: {
            ShotStyle.HEADER: [
                "¡No llega {keeper} al testarazo inapelable!\n¡GOOOOOL de {primary} para {team_name}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
                "¡Cabezazo imperial directo a la escuadra!\n¡GOOOOOL de {primary}! {team_name} celebra el tanto.\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            ],
            ShotStyle.VOLLEY: [
                "¡Imparable la volea desde la frontal!\n¡GOOOOOLAZO de {primary} para {team_name}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
                "¡Engancha el balón en el aire sin dejarlo botar!\n¡GOOOOOL espectacular de {primary}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            ],
            ShotStyle.LOW_DRIVE: [
                "¡Golpea en la madera... y para dentro!\n¡GOOOOOL de {primary} para {team_name}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
                "¡Zurdazo seco junto a la cepa del poste!\n¡GOOOOOL de {primary}! {keeper} no puede llegar.\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
                "{keeper} llega a rozar el envío, pero el balón se cuela dentro.\n¡GOOOOOL de {team_name}! ¡Firma {primary}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            ],
            ShotStyle.CURLED: [
                "¡Limpia las telarañas de la escuadra con rosca!\n¡GOOOOOLAZO de {primary} para {team_name}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
                "¡Parábola imposible para {keeper}!\n¡GOOOOOL de {primary}! ¡Bang, salió el pistolero!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            ],
            ShotStyle.ONE_ON_ONE: [
                "¡Define con sangre fría ante {keeper}!\n¡GOOOOOL de {primary} para {team_name}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
                "{keeper} cae vencido y {primary} define al palo largo.\n¡GOOOOOL de {team_name}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            ],
            ShotStyle.FREE_KICK: [
                "¡Directo a la escuadra por encima de la barrera!\n¡GOOOOOLAZO de falta de {primary} ({team_name})!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            ],
            ShotStyle.REBOUND: [
                "{keeper} salvó el primer tiro, pero queda el balón suelto.\n¡GOOOOOL de {primary}! ¡La defensa se ha ido a por uvas!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
                "¡No perdona el rechace a bocajarro!\n¡GOOOOOL oportunista de {primary} para {team_name}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ...",
            ],
        },
    },
    "en": {
        EventType.SHOT_ON_TARGET: {
            ShotStyle.HEADER: ["Powerful downward header by {primary}!\nFlying straight inside the post!"],
            ShotStyle.VOLLEY: ["Crisp first-time volley from {primary}!\nScreaming toward goal!"],
            ShotStyle.LOW_DRIVE: ["Low driven strike by {primary}!\nFizzing across the turf!"],
            ShotStyle.CURLED: ["Curled effort from {primary}!\nBending toward the far top corner!"],
            ShotStyle.ONE_ON_ONE: ["One-on-one chance against {keeper}!\n{primary} tries to slip it past him!"],
            ShotStyle.FREE_KICK: ["{primary} bends the direct free kick up and over the wall on target!"],
            ShotStyle.REBOUND: ["Sharp snap-shot on the rebound by {primary} from close range!"],
        },
        EventType.SHOT_OFF_TARGET: {
            ShotStyle.HEADER: ["{primary} rises high to win the header...\nSteers it just over the bar!"],
            ShotStyle.VOLLEY: ["{primary} catches the volley sweet!\nWhistles over the bar!"],
            ShotStyle.LOW_DRIVE: ["{primary}'s low drive beats {keeper}...\nClips the outside of the post and goes wide!"],
            ShotStyle.CURLED: ["Curled effort from {primary} drifts inches past the far post!"],
            ShotStyle.ONE_ON_ONE: ["{primary} tries a cheeky lob over {keeper}...\nDrops just over the crossbar!"],
            ShotStyle.FREE_KICK: ["{primary}'s direct free kick clears the wall and rattles the crossbar!"],
            ShotStyle.REBOUND: ["{primary} snatches at the rebound under pressure and blazes over!"],
        },
        EventType.SAVE: {
            ShotStyle.HEADER: ["Reflex fingertip save by {primary} to turn {secondary}'s header away!"],
            ShotStyle.VOLLEY: ["Flying parry from {primary} to keep out {secondary}'s fierce volley!"],
            ShotStyle.LOW_DRIVE: ["Quick low stop with an outstretched foot by {primary} against {secondary}!"],
            ShotStyle.CURLED: ["Full-stretch dive by {primary} to hold the curling strike cleanly!"],
            ShotStyle.ONE_ON_ONE: ["Brave block by {primary}, spreading wide to deny {secondary} one-on-one!"],
            ShotStyle.FREE_KICK: ["{primary} scrambles across goal and palms the free kick away!"],
            ShotStyle.REBOUND: ["Heroic double save by {primary} from point-blank range!"],
        },
        EventType.GOAL: {
            ShotStyle.HEADER: ["GOAL! Towering header by {primary} for {team_name}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ..."],
            ShotStyle.VOLLEY: ["WHAT A VOLLEY! {primary} buries it for {team_name}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ..."],
            ShotStyle.LOW_DRIVE: ["Off the inside of the post and IN! GOAL for {primary}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ..."],
            ShotStyle.CURLED: ["GOAL! Top-corner curler by {primary} for {team_name}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ..."],
            ShotStyle.ONE_ON_ONE: ["GOAL! Cool one-on-one finish by {primary}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ..."],
            ShotStyle.FREE_KICK: ["GOAL FROM THE FREE KICK! {primary} whips it past {keeper}!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ..."],
            ShotStyle.REBOUND: ["GOAL ON THE REBOUND! {primary} taps home the loose ball!\n{score_context}\n{home_name} {hs}-{as_} {away_name} ..."],
        },
    },
}

_SAVE_CORNER_TEMPLATES: dict[str, list[str]] = {
    "es": [
        "¡{primary} vuela y desvía el balón con la punta de los dedos!\nEnvío por la línea de fondo. ¡Será córner!",
        "¡Paradón de {primary}!\nMete una manopla prodigiosa para desviar a saque de esquina.",
        "¡Reacción felina de {primary}!\nSaca el cuero por encima del larguero a córner.",
    ],
    "en": [
        "Acrobatic fingertip save by {primary}!\nTips the fierce strike behind for a corner kick!",
    ],
}

_SAVE_REBOUND_TEMPLATES: dict[str, list[str]] = {
    "es": [
        "¡{primary} despeja apurado en primera instancia!\nNo puede blocar y el rechace queda vivo en el área.",
        "¡Parada de reflejos de {primary} al disparo de {secondary}!\nEl cuero queda suelto dentro del área chica.",
        "{primary} rechaza como puede hacia delante...\n¡Ojo que la jugada continúa viva en el área pequeña!",
        "¡Salva {primary} el primer remate de {secondary}!\nPero la pelota queda dividida frente a la portería.",
    ],
    "en": [
        "{primary} parries {secondary}'s fierce effort!\nThe ball drops loose right inside the six-yard box!",
    ],
}

_SHOT_OFF_CORNER_TEMPLATES: dict[str, list[str]] = {
    "es": [
        "El disparo de {primary} rebota en un zaguero.\n¡Por centímetros no sorprende! Sale por línea de fondo.",
        "¡Tapona in extremis la defensa el chut de {primary}!\nEl balón desviado se marcha junto al banderín de córner.",
        "Toca en un defensor el golpeo de {primary} y cambia de trayectoria.\n¡Se escapa rozando el poste a saque de esquina!",
    ],
    "en": [
        "{primary}'s fierce strike takes a crucial deflection off a defender and spins behind the goal line!",
    ],
}

_WOODWORK_REBOUND_TEMPLATES: dict[str, list[str]] = {
    "es": [
        "¡AL PALOOOOO!\nEl latigazo de {primary} hace vibrar la madera.\n¡El rechace queda vivo dentro del área!",
        "¡TRALLAZO AL LARGUERO DE {primary}!\n{keeper} había volado sin llegar al cuero.\nLa pelota vuelve dividida al corazón del área.",
        "¡EN LA CRUCETA!\nZapatazo tremendo de {primary} que escupe el poste.\n¡Ojo porque la jugada continúa viva en el área!",
    ],
    "en": [
        "OFF THE POST! {primary}'s fierce strike bounces right back into play!\nThe rebound drops loose inside the penalty box!",
    ],
}

_WOODWORK_OUT_TEMPLATES: dict[str, list[str]] = {
    "es": [
        "¡AL PALOOOOO!\nEl disparo ajustado de {primary} se estrella en el poste.\n{keeper} resopla aliviado viendo salir el balón.",
        "¡ESTREMECE EL LARGUERO {primary}!\nGolpeo seco desde la frontal que besa el travesaño.\nSe pierde por centímetros por la línea de fondo.",
        "¡A LA MADERA!\n{primary} supera la estirada de {keeper}.\nEl poste derecho evita el tanto sobre la línea.",
    ],
    "en": [
        "OFF THE CROSSBAR! {primary} beats {keeper} cleanly!\nThe woodwork denies a certain goal and bounces behind!",
    ],
}

_SHOT_BLOCKED_CORNER_TEMPLATES: dict[str, list[str]] = {
    "es": [
        "{primary} arma el golpeo con todo dentro del área.\n¡{defender} se lanza a ras de césped y tapona!\nEl cuero sale rebotado hacia el banderín de córner.",
        "Chut seco de {primary} buscando puerta.\n{defender} mete el cuerpo de forma providencial.\nDesvía la trayectoria por la línea de fondo. ¡Córner!",
    ],
    "en": [
        "{primary} unleashes a fierce effort!\n{defender} flings himself across the path and deflects it for a corner!",
    ],
}

_SUB_BLOCKED_TEMPLATES: dict[str, dict[str, list[str]]] = {
    "es": {
        "WINDOWS_EXHAUSTED": [
            "{team_manager} prepara la entrada de {primary}.\nEl cuarto árbitro frena el cambio en la banda.\n{team_name} agotó sus {windows_max} ventanas de cambio.",
            "Protesta {team_manager} ante {referee} y la mesa.\n{primary} ya esperaba junto a la cal por {secondary}.\nSin ventanas libres no se autoriza la sustitución.",
        ],
        "QUOTA_EXHAUSTED": [
            "{team_manager} pide paso para {primary} en la banda.\nEl colegiado recuerda que no quedan sustituciones.\n{team_name} ya consumió los {subs_max} cambios.",
        ],
        "INJURY_NO_WINDOWS": [
            "Contratiempo grave: {secondary} no puede seguir.\n{team_manager} agota argumentos ante el cuarto árbitro.\nSin ventanas libres, {team_name} queda en inferioridad.",
        ],
    },
    "en": {
        "WINDOWS_EXHAUSTED": [
            "{team_manager} tries to bring on {primary} for {secondary}.\nFourth official blocks it: all {windows_max} windows are gone!",
        ],
        "QUOTA_EXHAUSTED": [
            "{team_manager} calls for {primary}, but all {subs_max} substitutes have been used.",
        ],
        "INJURY_NO_WINDOWS": [
            "Big blow as {secondary} hobbles off injured.\n{team_manager} has no substitution windows left!",
        ],
    },
}

_AGG_CHANGE_TEMPLATES: dict[str, dict[str, list[str]]] = {
    "es": {
        "UP": [
            "{team_manager} pide un paso al frente desde la cal.\nSube el tono competitivo de {team_name}.\nPresión mucho más agresiva sobre cada balón.",
            "Gesticula {team_manager} apretando los puños.\n{team_name} eleva la intensidad en los duelos.\nNo quiere regalar ni un metro a {opp_name}.",
        ],
        "DOWN": [
            "{team_manager} pide cabeza fría a sus futbolistas.\n{team_name} rebaja revoluciones para evitar rojas.\nControl posicional y pausa en cada choque.",
            "Llamada a la calma de {team_manager} en la banda.\nOrdena contener las entradas en zona de riesgo.\nPrioriza el orden táctico frente a {opp_name}.",
        ],
    },
    "en": {
        "UP": [
            "{team_manager} urges {team_name} to step up the press!\nTackling intensity noticeably rises.",
        ],
        "DOWN": [
            "{team_manager} signals for calm and discipline.\n{team_name} dials back risky challenges.",
        ],
    },
}

_MANAGER_REACTION_TEMPLATES: dict[str, dict[str, list[str]]] = {
    "es": {
        "VAR_DISALLOWED": [
            "Se lleva las manos a la cabeza {team_manager}.\nEl técnico pide explicaciones al cuarto árbitro.\nCalma tensa junto al banquillo de {team_name}.",
        ],
        "RED_CARD": [
            "Rostro serio de {team_manager} en el área técnica.\nLlama de inmediato a su capitán para reordenar.\n{team_name} deberá resistir en inferioridad.",
        ],
        "PENALTY_OVERTURNED": [
            "Protestas de {team_manager} tras la rectificación.\nMientras tanto, {opp_manager} respira en su zona.\nMáxima tensión entre ambos banquillos.",
        ],
    },
    "en": {
        "VAR_DISALLOWED": [
            "{team_manager} holds his head in disbelief after the VAR call!\nAnimated talks with the fourth official.",
        ],
        "RED_CARD": [
            "{team_manager} immediately summons the captain.\n{team_name} reshapes urgently down to ten men.",
        ],
        "PENALTY_OVERTURNED": [
            "{team_manager} fumes on the touchline after the VAR reversal!\nHuge relief for {opp_manager}.",
        ],
    },
}

_CORNER_KICK_TEMPLATES: dict[str, dict[str, list[str]]] = {
    "es": {
        "CLEARED": [
            "¡CÓRNER!\n{secondary} sirve un envío cerrado al primer palo.\n{defender} se lanza de cabeza y despeja con firmeza.",
            "¡Saque de esquina para {team_name}!\nLanza {secondary} al punto de penalti.\n{defender} gana el salto en el área chica y aleja el peligro.",
            "¡Córner botado con efecto por {secondary}!\n{defender} se anticipa a todos y rechaza el centro.",
        ],
        "KEEPER_PUNCH": [
            "¡CÓRNER!\n{secondary} cuelga el balón al corazón del área.\n{keeper} sale con autoridad y despeja de puños.",
            "¡Saque de esquina para {team_name} botado por {secondary}!\n{keeper} impone su ley por alto y aleja el cuero de puños.",
        ],
        "SHOT": [
            "¡CÓRNER!\n{secondary} pone rosca cerrada al primer palo.\n{primary} se anticipa a {defender} para conectar de cabeza.",
            "¡Saque de esquina para {team_name}!\n{secondary} cuelga un balón medido al punto de penalti.\n{primary} rompe la marca de {defender} listo para rematar.",
        ],
    },
    "en": {
        "CLEARED": [
            "Corner kick for {team_name}!\n{secondary} delivers a dangerous inswinger!\n{defender} rises bravely and heads the danger clear!",
        ],
        "KEEPER_PUNCH": [
            "Corner kick for {team_name}!\n{secondary} whips it into the six-yard box, but {keeper} punches decisively clear!",
        ],
        "SHOT": [
            "Corner kick for {team_name}!\n{secondary} whips it toward the near post.\n{primary} leaps above {defender}!",
        ],
    },
}

_SUBSTITUTION_TEMPLATES: dict[str, dict[str, list[str]]] = {
    "es": {
        "INJURY": [
            "Cambio obligado en {team_name}: no puede continuar {secondary}.\nEntra de urgencia {primary} para ubicarse de {pos}.",
            "{secondary} abandona el césped lesionado entre ánimos de la grada.\n{primary} ocupa su plaza como {pos}.",
            "Está decepcionado {secondary} porque las molestias le impiden seguir.\nSu relevo será {primary} en el puesto de {pos}.",
        ],
        "TACTICAL": [
            "Mueve el banquillo {team_manager}: entra {primary} por {secondary}.\nEl recién ingresado actuará como {pos}.",
            "Relevo táctico de {team_manager}: {primary} sustituye a {secondary}.\nPasará a desempeñar el rol de {pos}.",
            "{team_manager} da las últimas consignas a {primary}.\nReleva a {secondary} y ocupa el puesto de {pos}.",
            "Aplausos de la afición para {secondary}, que cede su sitio a {primary}.\nSe situará como {pos} bajo orden de {team_manager}.",
            "Agita la pizarra {team_manager} buscando piernas frescas.\nSale {secondary} y entra {primary} como {pos}.",
        ],
        "FORCED": [
            "Reajuste obligado en la portería de {team_name}: entra {primary} por {secondary}.\nSe sitúa bajo palos ({pos}).",
        ],
    },
    "en": {
        "INJURY": [
            "Forced injury substitution for {team_name}: {secondary} limps off.\n{primary} comes on to play {pos}.",
        ],
        "TACTICAL": [
            "Tactical switch for {team_name}: {primary} replaces {secondary}.\nSlots into the {pos} position.",
        ],
        "FORCED": [
            "Emergency goalkeeper change for {team_name}: {primary} replaces {secondary} in goal ({pos}).",
        ],
    },
}

_EXHAUSTION_INJURY_TEMPLATES: dict[str, list[str]] = {
    "es": [
        "¡Pinchazo muscular por agotamiento en {team_name}!\n{primary} no puede más y cae tendido pidiendo asistencia.",
        "¡El físico dice basta para {primary}!\n{team_name} pierde a su jugador por sobrecarga muscular.",
    ],
    "en": [
        "Muscle pull from sheer fatigue for {team_name}!\n{primary} pulls up injured and cannot continue.",
    ],
}

_FOUL_ZONE_TEMPLATES: dict[str, dict[str, list[str]]] = {
    "es": {
        "MIDFIELD": [
            "{primary} llega tarde al cruce sobre {victim} en {lane}.\nFalta táctica clara para frenar la progresión.",
            "{primary} agarra de la camiseta a {victim} en {lane}.\n{referee} detiene el juego al instante.",
            "{primary} traba por detrás a {victim} en la zona ancha.\nCortó el avance antes de que ganara velocidad.",
            "{primary} derriba abajo a {victim} en {lane}.\nFalta en el centro del campo para recomponer líneas.",
        ],
        "BOX_EDGE": [
            "{primary} derrumba a {victim} justo en el balcón del área.\n{referee} señala una falta muy peligrosa en la frontal.",
            "{primary} llega un segundo tarde y traba a {victim} en la media luna.\nInfracción comprometida en la corona del área.",
        ],
        "PENALTY_BOX_OUTFIELD": [
            "{primary} llega tarde dentro del área y arrolla a {victim}.\nJugada muy comprometida en la zona de castigo.",
            "¡Agarrón ostensible de {primary} sobre {victim} en el área!\nLe impide armar el disparo cuando ya encaraba puerta.",
        ],
        "PENALTY_BOX_GK": [
            "¡Salida temeraria de {primary}, que arrolla a {victim}!\nEl guardameta llega tarde en el mano a mano dentro del área.",
            "{primary} se lanza a los pies de {victim} dentro del área.\nImpacta al delantero en lugar del esférico.",
        ],
    },
    "en": {
        "MIDFIELD": [
            "{primary} clips {victim}'s heels in {lane}.\nClear tactical foul in midfield.",
        ],
        "BOX_EDGE": [
            "{primary} brings {victim} down right on the edge of the box!\nDangerous free-kick position.",
        ],
        "PENALTY_BOX_OUTFIELD": [
            "{primary} lunges in late and trips {victim} inside the penalty area!",
        ],
        "PENALTY_BOX_GK": [
            "Reckless rush off his line by {primary}, bringing {victim} down inside the box!",
        ],
    },
}

_FOUL_SEVERE_TEMPLATES: dict[str, dict[str, list[str]]] = {
    "es": {
        "MIDFIELD": [
            "¡Entrada muy dura de {primary} sobre {victim} en {lane}!\n{referee} lleva el silbato a la boca de inmediato.",
            "{primary} barre a ras de suelo y caza a {victim} a destiempo.\n¡Falta fortísima en {lane}!",
        ],
        "BOX_EDGE": [
            "¡Duro derribo de {primary} sobre {victim} en el borde del área!\nLe cortó el paso con una entrada muy severa.",
        ],
        "PENALTY_BOX_OUTFIELD": [
            "¡Entrada durísima a destiempo de {primary} sobre {victim} dentro del área!",
        ],
        "PENALTY_BOX_GK": [
            "¡Salida durísima de {primary}, que derriba sin balón a {victim} en el área!",
        ],
    },
    "en": {
        "MIDFIELD": [
            "Reckless lunge by {primary} on {victim} in {lane}!\n{referee} blows sharply immediately.",
        ],
    },
}

_YELLOW_CARD_SEVERE_TEMPLATES: dict[str, list[str]] = {
    "es": [
        "¡Tarjeta amarilla clara para {primary}!\n{referee} no duda en castigar la dureza de la acción.",
        "{referee} echa mano al bolsillo sin contemplaciones.\nCartulina amarilla muy merecida para {primary}.",
        "¡Amonestación indiscutible para {primary}!\n{referee} apunta el dorsal en su libreta.",
    ],
    "en": [
        "Clear yellow card shown to {primary} by {referee} (+{dp} DP).",
    ],
}

_YELLOW_CARD_TACTICAL_TEMPLATES: dict[str, list[str]] = {
    "es": [
        "¡Tarjeta amarilla para {primary}!\n{referee} castiga la falta táctica en el inicio de la contra.",
        "{referee} lo tenía ya advertido de acciones anteriores.\nCartulina amarilla para {primary}.",
        "{referee} busca en el bolsillo y muestra la amarilla a {primary}.",
        "Cartulina amarilla para {primary} por cortar el avance.\nQuizá algo riguroso {referee} en esta decisión.",
    ],
    "en": [
        "{referee} books {primary} with a yellow card for the tactical foul (+{dp} DP).",
    ],
}

_ICONIC_MARKERS: tuple[str, ...] = (
    "cola de vaca",
    "folha seca",
    "tercer anfiteatro",
    "fotógrafo",
    "pisa un charco",
    "pistolero",
    "a por uvas",
    "caer con nieve",
    "cruyff",
)

_XG_PAREN_RE = re.compile(r"\s*\(xG:\s*\d+(?:\.\d+)?\)", re.IGNORECASE)
_MULTI_SPACE_RE = re.compile(r"\s{2,}")
_WORD_UNDERSCORE_RE = re.compile(r"(?<=\w)_(?=\w)")
_ICONIC_TEMPLATE_CACHE: dict[str, bool] = {}


def clean_display_name(raw: object) -> str:
    """Convert ESMS underscore player/team identifiers (`Jordi_Cano`) to natural names (`Jordi Cano`)."""
    if raw is None:
        return ""
    text = str(raw)
    if "_" not in text and "  " not in text:
        return text.strip()
    text = text.replace("_", " ")
    return _MULTI_SPACE_RE.sub(" ", text).strip()


def sanitize_commentary_text(text: str) -> str:
    """Strip any legacy `(xG: 0.16)` tags and convert underscore player tokens (`Jordi_Cano`) to spaces."""
    cleaned = _XG_PAREN_RE.sub("", text) if "(xG:" in text or "(xg:" in text else text
    if "_" in cleaned:
        cleaned = _WORD_UNDERSCORE_RE.sub(" ", cleaned)
    return cleaned


def _is_iconic_template(template: str) -> bool:
    cached = _ICONIC_TEMPLATE_CACHE.get(template)
    if cached is not None:
        return cached
    low = template.lower()
    res = any(marker in low for marker in _ICONIC_MARKERS)
    _ICONIC_TEMPLATE_CACHE[template] = res
    return res


class Narrator:
    """Produces localized journalistic commentary strings with deterministic fallback."""

    def __init__(
        self,
        language: str = "es",
        custom_templates: dict[str, list[str]] | None = None,
        referee_name: str | None = None,
    ) -> None:
        self.language = language if language in _MESSAGES else "es"
        self.custom_templates = custom_templates or {}
        self.referee_profile = get_referee_profile(referee_name)
        self.referee_short = (
            self.referee_profile.short_name
            if referee_name
            else ("el colegiado" if self.language == "es" else "the referee")
        )
        self._used_indices: dict[tuple[object, ...], set[int]] = {}
        self._iconic_used_count = 0

    def format_minute(self, minute: int, added_minute: int) -> str:
        """Render minute label such as \"45+2'\" or \"67'\"."""
        if added_minute > 0:
            return f"{minute}+{added_minute}'"
        return f"{minute}'"

    def translate_lane(self, lane: Lane | None) -> str:
        """Return localized lane name."""
        if lane is None:
            return ""
        return _LANE_LABEL[self.language].get(lane, lane.value.lower())

    def translate_tactic(self, tactic_code: str) -> str:
        """Return journalistic description for a tactic code."""
        code = (tactic_code or "N").strip().upper()
        return _TACTIC_LABEL.get(self.language, _TACTIC_LABEL["es"]).get(code, code)

    def translate_archetype(self, archetype: PlayArchetype | str | None) -> str:
        """Return human-readable label for a PlayArchetype."""
        if not archetype:
            return ""
        try:
            enum_val = PlayArchetype(archetype)
        except ValueError:
            return str(archetype)
        return _ARCHETYPE_LABEL.get(self.language, _ARCHETYPE_LABEL["es"]).get(
            enum_val, enum_val.value
        )

    def translate_reason(self, reason: str) -> str:
        """Return localized VAR decision explanation."""
        return _VAR_REASON_TEXT[self.language].get(reason, reason)

    def _select_templates_with_key(
        self,
        event_type: EventType,
        archetype: object = None,
        shot_style: object = None,
        foul_zone: object = None,
        tackle_style: object = None,
        save_style: object = None,
        miss_style: object = None,
        corner_outcome: object = None,
        is_aerial: object = False,
        sub_reason: object = None,
        foul_severity: object = None,
        agg_dir: object = None,
        reaction_kind: object = None,
        injury_cause: object = None,
    ) -> tuple[tuple[object, ...], list[str] | None]:
        arch: PlayArchetype | None = None
        if archetype:
            try:
                arch = PlayArchetype(str(archetype))
            except ValueError:
                arch = None

        style: ShotStyle | None = None
        if shot_style:
            try:
                style = ShotStyle(str(shot_style))
            except ValueError:
                style = None

        aerial = bool(is_aerial)

        if event_type == EventType.CORNER_KICK:
            out_raw = str(corner_outcome or "").upper()
            outcome_key = out_raw if out_raw in ("SHOT", "KEEPER_PUNCH") else "CLEARED"
            pool = _CORNER_KICK_TEMPLATES.get(self.language, {}).get(outcome_key)
            if pool:
                return ("CORNER_KICK", outcome_key), pool

        if (
            event_type in (EventType.ASSISTED_CHANCE, EventType.SOLO_CHANCE)
            and arch is not None
        ):
            if arch == PlayArchetype.WING_OVERLOAD_CROSS:
                if style == ShotStyle.HEADER:
                    pool = _WING_CROSS_AERIAL_TEMPLATES.get(self.language)
                    if pool:
                        return ("CHANCE_WING", event_type.value, "AERIAL"), pool
                elif style == ShotStyle.LOW_DRIVE:
                    pool = _WING_CROSS_LOW_TEMPLATES.get(self.language)
                    if pool:
                        return ("CHANCE_WING", event_type.value, "LOW"), pool
                else:
                    aerial_p = _WING_CROSS_AERIAL_TEMPLATES.get(self.language, [])
                    low_p = _WING_CROSS_LOW_TEMPLATES.get(self.language, [])
                    combined = [*aerial_p, *low_p]
                    if combined:
                        return ("CHANCE_WING", event_type.value, "BOTH"), combined
            pool = _ARCHETYPE_CHANCE_TEMPLATES.get(self.language, {}).get(arch)
            if pool:
                return ("CHANCE_ARCH", event_type.value, arch.value), pool

        if event_type == EventType.TACKLE:
            t_style = str(tackle_style or "").upper()
            if t_style == "PLAY_ON":
                if aerial:
                    pool = _PLAY_ON_AERIAL_TEMPLATES.get(self.language)
                    if pool:
                        return ("TACKLE_STYLE", "PLAY_ON_AERIAL"), pool
                pool = _PLAY_ON_TACKLE_TEMPLATES.get(self.language)
                if pool:
                    return ("TACKLE_STYLE", "PLAY_ON"), pool
            if t_style == "CORNER":
                if aerial:
                    pool = _TACKLE_CORNER_AERIAL_TEMPLATES.get(self.language)
                    if pool:
                        return ("TACKLE_STYLE", "CORNER_AERIAL"), pool
                pool = _TACKLE_CORNER_TEMPLATES.get(self.language)
                if pool:
                    return ("TACKLE_STYLE", "CORNER"), pool
            if arch is not None:
                pool = _ARCHETYPE_TACKLE_TEMPLATES.get(self.language, {}).get(arch)
                if pool:
                    return ("TACKLE_ARCH", arch.value), pool

        if event_type == EventType.SAVE:
            s_style = str(save_style or "").upper()
            if s_style == "REBOUND":
                pool = _SAVE_REBOUND_TEMPLATES.get(self.language)
                if pool:
                    return ("SAVE_STYLE", "REBOUND"), pool
            if s_style == "CORNER":
                pool = _SAVE_CORNER_TEMPLATES.get(self.language)
                if pool:
                    return ("SAVE_STYLE", "CORNER"), pool

        if (
            event_type == EventType.SHOT_OFF_TARGET
            and str(miss_style or "").upper() == "DEFLECTED_CORNER"
        ):
            pool = _SHOT_OFF_CORNER_TEMPLATES.get(self.language)
            if pool:
                return ("MISS_STYLE", "DEFLECTED_CORNER"), pool

        if (
            event_type
            in (
                EventType.SHOT_ON_TARGET,
                EventType.SHOT_OFF_TARGET,
                EventType.SAVE,
                EventType.GOAL,
            )
            and style is not None
        ):
            pool = (
                _SHOT_STYLE_TEMPLATES.get(self.language, {})
                .get(event_type, {})
                .get(style)
            )
            if pool:
                return ("SHOT_STYLE", event_type.value, style.value), pool

        if event_type == EventType.FOUL and foul_zone:
            zone_str = str(foul_zone)
            sev = str(foul_severity or "TACTICAL").upper()
            if sev in ("RECKLESS", "HARD"):
                sev_pool = _FOUL_SEVERE_TEMPLATES.get(self.language, {}).get(zone_str)
                if sev_pool:
                    return ("FOUL", zone_str, "SEVERE"), sev_pool
            pool = _FOUL_ZONE_TEMPLATES.get(self.language, {}).get(zone_str)
            if pool:
                return ("FOUL", zone_str, "TACTICAL"), pool

        if event_type == EventType.YELLOW_CARD:
            sev = str(foul_severity or "").upper()
            if sev in ("RECKLESS", "HARD"):
                pool = _YELLOW_CARD_SEVERE_TEMPLATES.get(self.language)
                if pool:
                    return ("YELLOW", "SEVERE"), pool
            elif sev == "TACTICAL":
                pool = _YELLOW_CARD_TACTICAL_TEMPLATES.get(self.language)
                if pool:
                    return ("YELLOW", "TACTICAL"), pool

        if event_type == EventType.SUBSTITUTION:
            s_reason = str(sub_reason or "TACTICAL").upper()
            sub_map = _SUBSTITUTION_TEMPLATES.get(self.language, {})
            pool = sub_map.get(s_reason) or sub_map.get("TACTICAL")
            if pool:
                return ("SUB", s_reason), pool

        if event_type == EventType.WOODWORK:
            m_style = str(miss_style or "WOODWORK_OUT").upper()
            if m_style == "WOODWORK_REBOUND":
                pool = _WOODWORK_REBOUND_TEMPLATES.get(self.language)
                if pool:
                    return ("WOODWORK", "REBOUND"), pool
            pool = _WOODWORK_OUT_TEMPLATES.get(self.language)
            if pool:
                return ("WOODWORK", "OUT"), pool

        if (
            event_type == EventType.SHOT_BLOCKED
            and str(miss_style or "").upper() == "BLOCKED_CORNER"
        ):
            pool = _SHOT_BLOCKED_CORNER_TEMPLATES.get(self.language)
            if pool:
                return ("SHOT_BLOCKED", "CORNER"), pool

        if event_type == EventType.INJURY and str(injury_cause or "").upper() == "EXHAUSTION":
            pool = _EXHAUSTION_INJURY_TEMPLATES.get(self.language)
            if pool:
                return ("INJURY", "EXHAUSTION"), pool

        if event_type == EventType.SUB_BLOCKED:
            b_reason = str(sub_reason or "WINDOWS_EXHAUSTED").upper()
            b_map = _SUB_BLOCKED_TEMPLATES.get(self.language, {})
            pool = b_map.get(b_reason) or b_map.get("WINDOWS_EXHAUSTED")
            if pool:
                return ("SUB_BLOCKED", b_reason), pool

        if event_type == EventType.AGG_CHANGE:
            a_dir = str(agg_dir or "UP").upper()
            a_map = _AGG_CHANGE_TEMPLATES.get(self.language, {})
            pool = a_map.get(a_dir) or a_map.get("UP")
            if pool:
                return ("AGG_CHANGE", a_dir), pool

        if event_type == EventType.MANAGER_REACTION:
            r_kind = str(reaction_kind or "VAR_DISALLOWED").upper()
            r_map = _MANAGER_REACTION_TEMPLATES.get(self.language, {})
            pool = r_map.get(r_kind)
            if pool:
                return ("MANAGER_REACTION", r_kind), pool

        if self.custom_templates:
            custom_pool = self.custom_templates.get(event_type.value)
            if custom_pool:
                return ("CUSTOM", event_type.value), list(custom_pool)

        return ("DEFAULT", event_type.value), _MESSAGES[self.language].get(event_type)

    def _select_templates(
        self,
        event_type: EventType,
        archetype: object = None,
        shot_style: object = None,
        foul_zone: object = None,
        tackle_style: object = None,
        save_style: object = None,
        miss_style: object = None,
        corner_outcome: object = None,
        is_aerial: object = False,
        sub_reason: object = None,
        foul_severity: object = None,
        agg_dir: object = None,
        reaction_kind: object = None,
        injury_cause: object = None,
    ) -> list[str] | None:
        _, templates = self._select_templates_with_key(
            event_type,
            archetype=archetype,
            shot_style=shot_style,
            foul_zone=foul_zone,
            tackle_style=tackle_style,
            save_style=save_style,
            miss_style=miss_style,
            corner_outcome=corner_outcome,
            is_aerial=is_aerial,
            sub_reason=sub_reason,
            foul_severity=foul_severity,
            agg_dir=agg_dir,
            reaction_kind=reaction_kind,
            injury_cause=injury_cause,
        )
        return templates

    def _pick_template(
        self, pool_key: tuple[object, ...], templates: list[str], rng: random.Random
    ) -> str:
        if len(templates) == 1:
            chosen = templates[0]
            if _is_iconic_template(chosen):
                self._iconic_used_count += 1
            return chosen
        used = self._used_indices.setdefault(pool_key, set())
        available = [i for i in range(len(templates)) if i not in used]
        has_any_sober = any(not _is_iconic_template(t) for t in templates)
        sober_available = [i for i in available if not _is_iconic_template(templates[i])]
        if not available or (has_any_sober and not sober_available):
            used_iconic = {
                i
                for i in used
                if 0 <= i < len(templates) and _is_iconic_template(templates[i])
            }
            used.clear()
            total_iconic = sum(1 for t in templates if _is_iconic_template(t))
            if len(used_iconic) < total_iconic:
                used.update(used_iconic)
            available = [i for i in range(len(templates)) if i not in used]
            if not available:
                used.clear()
                available = list(range(len(templates)))
        if self._iconic_used_count >= 1 and has_any_sober:
            sober_cand = [i for i in available if not _is_iconic_template(templates[i])]
            if sober_cand:
                available = sober_cand
        weights = [
            (0.0 if self._iconic_used_count >= 1 else 0.05)
            if _is_iconic_template(templates[i])
            else 1.0
            for i in available
        ]
        if sum(weights) <= 0.0:
            weights = [1.0] * len(available)
        chosen_idx = rng.choices(available, weights=weights, k=1)[0]
        used.add(chosen_idx)
        chosen = templates[chosen_idx]
        if _is_iconic_template(chosen):
            self._iconic_used_count += 1
        return chosen

    def render(self, event_type: EventType, rng: random.Random, **kwargs: object) -> str:
        """Render a human commentary string for `event_type` with clean player names and no xG tags."""
        pool_key, templates = self._select_templates_with_key(
            event_type,
            archetype=kwargs.get("archetype"),
            shot_style=kwargs.get("shot_style"),
            foul_zone=kwargs.get("foul_zone"),
            tackle_style=kwargs.get("tackle_style"),
            save_style=kwargs.get("save_style"),
            miss_style=kwargs.get("miss_style"),
            corner_outcome=kwargs.get("corner_outcome"),
            is_aerial=kwargs.get("is_aerial", False),
            sub_reason=kwargs.get("sub_reason"),
            foul_severity=kwargs.get("foul_severity"),
            agg_dir=kwargs.get("agg_dir"),
            reaction_kind=kwargs.get("reaction_kind"),
            injury_cause=kwargs.get("injury_cause"),
        )
        if not templates:
            return f"[{event_type.value}] {kwargs}"

        # Normalize player/team names so underscores (`Jordi_Cano`) never appear in prose
        safe_kwargs = dict(kwargs)
        for key in (
            "primary",
            "secondary",
            "initiator",
            "progressor",
            "defender",
            "victim",
            "keeper",
            "home",
            "away",
            "home_name",
            "away_name",
            "home_manager",
            "away_manager",
            "team",
            "team_name",
            "team_manager",
            "opp",
            "opp_name",
            "opp_manager",
            "referee",
        ):
            if key in safe_kwargs and isinstance(safe_kwargs[key], str):
                safe_kwargs[key] = clean_display_name(safe_kwargs[key])

        fallback_actor = safe_kwargs.get("secondary") or safe_kwargs.get("primary") or ""
        if not safe_kwargs.get("initiator"):
            safe_kwargs["initiator"] = fallback_actor
        if not safe_kwargs.get("progressor"):
            safe_kwargs["progressor"] = fallback_actor
        if not safe_kwargs.get("secondary"):
            safe_kwargs["secondary"] = safe_kwargs.get("primary") or (
                "el atacante" if self.language == "es" else "the attacker"
            )
        if not safe_kwargs.get("defender"):
            safe_kwargs["defender"] = "su marcador" if self.language == "es" else "the defender"
        if not safe_kwargs.get("victim"):
            safe_kwargs["victim"] = safe_kwargs.get("secondary") or (
                "el atacante" if self.language == "es" else "the attacker"
            )
        if not safe_kwargs.get("keeper"):
            safe_kwargs["keeper"] = "el guardameta" if self.language == "es" else "the keeper"
        if not safe_kwargs.get("referee"):
            safe_kwargs["referee"] = self.referee_short

        if "opp" not in safe_kwargs or not safe_kwargs["opp"]:
            team_val = safe_kwargs.get("team")
            home_val = safe_kwargs.get("home")
            away_val = safe_kwargs.get("away")
            if team_val and home_val and away_val:
                safe_kwargs["opp"] = away_val if team_val == home_val else home_val
            else:
                safe_kwargs["opp"] = "el rival" if self.language == "es" else "the opponent"

        if not safe_kwargs.get("home_name"):
            safe_kwargs["home_name"] = safe_kwargs.get("home", "")
        if not safe_kwargs.get("away_name"):
            safe_kwargs["away_name"] = safe_kwargs.get("away", "")
        if not safe_kwargs.get("team_name"):
            safe_kwargs["team_name"] = safe_kwargs.get("team", "")
        if not safe_kwargs.get("opp_name"):
            safe_kwargs["opp_name"] = safe_kwargs.get("opp", "")
        if not safe_kwargs.get("team_manager"):
            safe_kwargs["team_manager"] = (
                f"el entrenador de {safe_kwargs['team_name']}"
                if self.language == "es"
                else f"the {safe_kwargs['team_name']} manager"
            )
        if not safe_kwargs.get("opp_manager"):
            safe_kwargs["opp_manager"] = (
                f"el técnico de {safe_kwargs['opp_name']}"
                if self.language == "es"
                else f"the {safe_kwargs['opp_name']} manager"
            )
        safe_kwargs.setdefault("score_context", "")
        safe_kwargs.setdefault(
            "added_detail",
            "Ritmo vivo y varias interrupciones en la fase decisiva."
            if self.language == "es"
            else "Steady closing stretch after second-half stoppages.",
        )
        safe_kwargs.setdefault("windows_max", 3)
        safe_kwargs.setdefault("subs_max", 5)
        safe_kwargs.setdefault("new_agg", 10)

        try:
            added_int = int(safe_kwargs.get("added", 2))
        except (TypeError, ValueError):
            added_int = 2
        safe_kwargs.setdefault("added_word", "minuto" if added_int == 1 else "minutos")

        tactic_val = str(safe_kwargs.get("tactic", ""))
        safe_kwargs.setdefault("tactic_label", self.translate_tactic(tactic_val))

        template = self._pick_template(pool_key, templates, rng)
        try:
            rendered = template.format(**safe_kwargs)
            summary_note = str(safe_kwargs.get("summary_note") or "").strip()
            if summary_note and event_type in (EventType.HALF_TIME, EventType.FULL_TIME):
                rendered = f"{rendered} {summary_note}"
            return sanitize_commentary_text(rendered)
        except Exception:
            return f"[{event_type.value}] {safe_kwargs}"
