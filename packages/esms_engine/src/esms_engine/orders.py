"""Safe lexer, recursive-descent AST parser, and evaluator for tactical conditional orders."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

from esms_engine.models import Phase, PlayerMatchState, Position
from esms_engine.tactics import PRIMARY_SKILL_MAP, TacticsMatrix

MAX_AST_DEPTH = 4
MAX_RULES_PER_TEAM = 50
VALID_OPS: frozenset[str] = frozenset({"=", "==", "!=", "<", "<=", ">", ">="})
ORDER_ACTIONS: frozenset[str] = frozenset({"TACTIC", "CHANGEPOS", "SUB", "PK_TAKER", "AGG"})
_AGG_DIRECTIVE_RE = re.compile(r"^AGG\s*:?\s*(-?\d+)$", re.IGNORECASE)


class OrderParseError(ValueError):
    """Raised when a conditional order fails syntax, security, or semantic validation."""


@dataclass(frozen=True, slots=True)
class PlayerSelector:
    """Identifies either a specific roster player or a positional target."""

    kind: Literal["ID", "INDEX", "NAME", "POSITION"]
    value: str | int | Position

    def to_dict(self) -> dict[str, Any]:
        val = self.value.value if isinstance(self.value, Position) else self.value
        return {"kind": self.kind, "value": val}


# --- Action AST Nodes ---


@dataclass(frozen=True, slots=True)
class ActionNode:
    """Base type for order actions."""

    def to_dict(self) -> dict[str, Any]:
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class TacticAction(ActionNode):
    new_tactic: str

    def to_dict(self) -> dict[str, Any]:
        return {"type": "TACTIC", "new_tactic": self.new_tactic}


@dataclass(frozen=True, slots=True)
class ChangePosAction(ActionNode):
    target: PlayerSelector
    new_position: Position

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "CHANGEPOS",
            "target": self.target.to_dict(),
            "new_position": self.new_position.value,
        }


@dataclass(frozen=True, slots=True)
class SubAction(ActionNode):
    out_target: PlayerSelector
    in_target: PlayerSelector
    new_position: Position

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "SUB",
            "out_target": self.out_target.to_dict(),
            "in_target": self.in_target.to_dict(),
            "new_position": self.new_position.value,
        }


@dataclass(frozen=True, slots=True)
class PkTakerAction(ActionNode):
    target: PlayerSelector

    def to_dict(self) -> dict[str, Any]:
        return {"type": "PK_TAKER", "target": self.target.to_dict()}


@dataclass(frozen=True, slots=True)
class AggAction(ActionNode):
    new_aggression: int

    def to_dict(self) -> dict[str, Any]:
        return {"type": "AGG", "new_aggression": self.new_aggression}


# --- Condition AST Nodes ---


@dataclass(frozen=True, slots=True)
class ConditionNode:
    """Base type for boolean condition expressions."""

    def evaluate(self, ctx: OrderEvaluationContext) -> bool:
        raise NotImplementedError

    def to_dict(self) -> dict[str, Any]:
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class AlwaysTrueCondition(ConditionNode):
    """Static unconditional predicate used for bare `AGG <n>` directives."""

    def evaluate(self, ctx: OrderEvaluationContext) -> bool:
        return True

    def to_dict(self) -> dict[str, Any]:
        return {"cond": "ALWAYS"}


@dataclass(frozen=True, slots=True)
class BoolExprAnd(ConditionNode):
    left: ConditionNode
    right: ConditionNode

    def evaluate(self, ctx: OrderEvaluationContext) -> bool:
        return self.left.evaluate(ctx) and self.right.evaluate(ctx)

    def to_dict(self) -> dict[str, Any]:
        return {"op": "AND", "left": self.left.to_dict(), "right": self.right.to_dict()}


@dataclass(frozen=True, slots=True)
class BoolExprOr(ConditionNode):
    left: ConditionNode
    right: ConditionNode

    def evaluate(self, ctx: OrderEvaluationContext) -> bool:
        return self.left.evaluate(ctx) or self.right.evaluate(ctx)

    def to_dict(self) -> dict[str, Any]:
        return {"op": "OR", "left": self.left.to_dict(), "right": self.right.to_dict()}


@dataclass(frozen=True, slots=True)
class BoolExprNot(ConditionNode):
    inner: ConditionNode

    def evaluate(self, ctx: OrderEvaluationContext) -> bool:
        return not self.inner.evaluate(ctx)

    def to_dict(self) -> dict[str, Any]:
        return {"op": "NOT", "inner": self.inner.to_dict()}


@dataclass(frozen=True, slots=True)
class MinuteCondition(ConditionNode):
    op: str
    value: int

    def evaluate(self, ctx: OrderEvaluationContext) -> bool:
        if self.op in ("=", "==") and ctx.added_minute > 0:
            return False
        return _compare(ctx.minute, self.op, self.value)

    def to_dict(self) -> dict[str, Any]:
        return {"cond": "MIN", "op": self.op, "value": self.value}


@dataclass(frozen=True, slots=True)
class ScoreCondition(ConditionNode):
    op: str
    value: int

    def evaluate(self, ctx: OrderEvaluationContext) -> bool:
        return _compare(ctx.score_diff, self.op, self.value)

    def to_dict(self) -> dict[str, Any]:
        return {"cond": "SCORE", "op": self.op, "value": self.value}


@dataclass(frozen=True, slots=True)
class CardOrInjuryEventCondition(ConditionNode):
    kind: Literal["YELLOW", "RED", "INJ"]
    target: PlayerSelector

    def evaluate(self, ctx: OrderEvaluationContext) -> bool:
        candidate_idx = (
            ctx.yellow_carded_slot
            if self.kind == "YELLOW"
            else ctx.red_carded_slot
            if self.kind == "RED"
            else ctx.injured_slot
        )
        if candidate_idx is None:
            return False
        return _selector_matches_slot(self.target, candidate_idx, ctx.team_slots)

    def to_dict(self) -> dict[str, Any]:
        return {"cond": self.kind, "target": self.target.to_dict()}


@dataclass(frozen=True, slots=True)
class FitnessCondition(ConditionNode):
    target: PlayerSelector
    op: str
    value: int

    def evaluate(self, ctx: OrderEvaluationContext) -> bool:
        if self.target.kind == "POSITION":
            pos = self.target.value
            return any(
                p.on_pitch and p.current_pos == pos and _compare(int(round(p.fatigue * 100)), self.op, self.value)
                for p in ctx.team_slots.values()
            )
        slot_idx = resolve_single_slot(self.target, ctx.team_slots)
        if slot_idx is None:
            return False
        p = ctx.team_slots[slot_idx]
        return p.on_pitch and _compare(int(round(p.fatigue * 100)), self.op, self.value)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cond": "FITNESS",
            "target": self.target.to_dict(),
            "op": self.op,
            "value": self.value,
        }


@dataclass(frozen=True, slots=True)
class RedCountCondition(ConditionNode):
    scope: Literal["OPP_RED", "TEAM_RED"]
    op: str
    value: int

    def evaluate(self, ctx: OrderEvaluationContext) -> bool:
        count = ctx.opp_red_count if self.scope == "OPP_RED" else ctx.own_red_count
        return _compare(count, self.op, self.value)

    def to_dict(self) -> dict[str, Any]:
        return {"cond": self.scope, "op": self.op, "value": self.value}


@dataclass(frozen=True, slots=True)
class AddedTimeCondition(ConditionNode):
    def evaluate(self, ctx: OrderEvaluationContext) -> bool:
        return ctx.phase in {
            Phase.ADDED_TIME_1,
            Phase.ADDED_TIME_2,
            Phase.ET_ADDED_1,
            Phase.ET_ADDED_2,
        }

    def to_dict(self) -> dict[str, Any]:
        return {"cond": "ADDED_TIME"}


@dataclass(frozen=True, slots=True)
class PhaseCondition(ConditionNode):
    expected: str

    def evaluate(self, ctx: OrderEvaluationContext) -> bool:
        alias_map = {
            "1T": Phase.FIRST_HALF.value,
            "2T": Phase.SECOND_HALF.value,
            "HT": Phase.HALF_TIME.value,
            "ET1": Phase.EXTRA_TIME_1.value,
            "ET2": Phase.EXTRA_TIME_2.value,
        }
        norm = alias_map.get(self.expected.upper(), self.expected.upper())
        return ctx.phase.value == norm

    def to_dict(self) -> dict[str, Any]:
        return {"cond": "PHASE", "expected": self.expected}


@dataclass(slots=True)
class ConditionalRule:
    """Parsed tactical order rule with optional ONCE guard."""

    raw_text: str
    action: ActionNode
    condition: ConditionNode
    once: bool = False
    executed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_text": self.raw_text,
            "once": self.once,
            "action": self.action.to_dict(),
            "condition": self.condition.to_dict(),
        }


@dataclass(frozen=True, slots=True)
class OrderEvaluationContext:
    """Snapshot passed to condition ASTs on every evaluation tick."""

    phase: Phase
    minute: int
    score_diff: int
    own_red_count: int
    opp_red_count: int
    yellow_carded_slot: int | None
    red_carded_slot: int | None
    injured_slot: int | None
    team_slots: dict[int, PlayerMatchState]
    added_minute: int = 0


def _compare(lhs: int, op: str, rhs: int) -> bool:
    if op in ("=", "=="):
        return lhs == rhs
    if op == "!=":
        return lhs != rhs
    if op == "<":
        return lhs < rhs
    if op == "<=":
        return lhs <= rhs
    if op == ">":
        return lhs > rhs
    if op == ">=":
        return lhs >= rhs
    raise OrderParseError(f"Operador desconocido: {op}")


def resolve_single_slot(
    selector: PlayerSelector, team_slots: dict[int, PlayerMatchState]
) -> int | None:
    """Resolve INDEX, NAME (with unique token fallback), or ID selector to 1-based slot."""
    if selector.kind == "INDEX":
        idx = int(selector.value)
        return idx if idx in team_slots else None
    if selector.kind == "NAME":
        target = str(selector.value).strip().casefold()
        target_norm = target.replace(" ", "_")
        for idx, p in team_slots.items():
            p_raw = p.info.name.strip().casefold()
            p_norm = p_raw.replace(" ", "_")
            if target in (p_raw, p_norm) or target_norm in (p_raw, p_norm):
                return idx
        # Fallback: match unique surname/token (e.g. "Bardghji" -> "R_Bardghji")
        token_matches = [
            idx
            for idx, p in team_slots.items()
            if target_norm in [tok.casefold() for tok in p.info.name.replace(" ", "_").split("_") if tok]
        ]
        if len(token_matches) == 1:
            return token_matches[0]
        return None
    if selector.kind == "ID":
        target_id = str(selector.value)
        for idx, p in team_slots.items():
            if p.player_id == target_id:
                return idx
    return None


def _selector_matches_slot(
    selector: PlayerSelector, slot_idx: int, team_slots: dict[int, PlayerMatchState]
) -> bool:
    if selector.kind == "POSITION":
        return team_slots[slot_idx].current_pos == selector.value
    return resolve_single_slot(selector, team_slots) == slot_idx


def select_worst_player_on_pos(
    position: Position, team_slots: dict[int, PlayerMatchState]
) -> int | None:
    """Return 1-based slot of the active on-pitch player with lowest primary contribution in `position`."""
    primary_skill = PRIMARY_SKILL_MAP[position]
    worst_idx: int | None = None
    worst_val = float("inf")

    for idx, player in team_slots.items():
        if not player.on_pitch or player.current_pos != position:
            continue
        if primary_skill == "st":
            val = float(player.info.st) * player.fatigue
        elif primary_skill == "tk":
            val = player.tk_contrib if player.tk_contrib > 0 else float(player.info.tk) * player.fatigue
        elif primary_skill == "ps":
            val = player.ps_contrib if player.ps_contrib > 0 else float(player.info.ps) * player.fatigue
        else:
            val = player.sh_contrib if player.sh_contrib > 0 else float(player.info.sh) * player.fatigue

        if val < worst_val:
            worst_val = val
            worst_idx = idx

    return worst_idx


def _tokenize_order(raw: str) -> list[str]:
    """Tokenize an order string preserving operators, commas, parentheses, and identifiers."""
    tokens: list[str] = []
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch.isspace():
            i += 1
            continue
        if ch in ("(", ")", ","):
            tokens.append(ch)
            i += 1
            continue
        if ch in ("<", ">", "=", "!"):
            if i + 1 < n and raw[i + 1] == "=":
                tokens.append(raw[i : i + 2])
                i += 2
            elif ch != "!":
                tokens.append(ch)
                i += 1
            else:
                raise OrderParseError(f"Operador inválido cerca de '{raw[i:]}'.")
            continue
        start = i
        while i < n and not raw[i].isspace() and raw[i] not in ("(", ")", ",", "<", ">", "=", "!"):
            i += 1
        tokens.append(raw[start:i])
    return tokens


def _parse_selector(
    tok: str,
    team_slots: dict[int, PlayerMatchState] | None,
    allow_position: bool,
) -> PlayerSelector:
    upper = tok.upper()
    if allow_position and upper in Position.__members__:
        return PlayerSelector(kind="POSITION", value=Position[upper])
    if tok.isdigit() or (tok.startswith("-") and tok[1:].isdigit()):
        idx = int(tok)
        if team_slots is not None and idx not in team_slots:
            raise OrderParseError(f"Número de jugador en alineación inválido: {idx}.")
        if idx < 1:
            raise OrderParseError(f"Número de jugador debe ser >= 1 (recibido: {idx}).")
        return PlayerSelector(kind="INDEX", value=idx)
    if team_slots is not None:
        by_id = next((p for p in team_slots.values() if p.player_id == tok), None)
        if by_id is not None:
            return PlayerSelector(kind="ID", value=by_id.player_id)
        by_name = next(
            (
                p
                for p in team_slots.values()
                if tok.strip().replace(" ", "_").casefold()
                in (
                    p.info.name.strip().casefold(),
                    p.info.name.strip().replace(" ", "_").casefold(),
                )
            ),
            None,
        )
        if by_name is not None:
            return PlayerSelector(kind="NAME", value=by_name.info.name)
        tok_norm = tok.strip().replace(" ", "_").casefold()
        token_matches = [
            p
            for p in team_slots.values()
            if tok_norm in [part.casefold() for part in p.info.name.replace(" ", "_").split("_") if part]
        ]
        if len(token_matches) == 1:
            return PlayerSelector(kind="NAME", value=token_matches[0].info.name)
        raise OrderParseError(f"Jugador '{tok}' no encontrado en la convocatoria.")
    return PlayerSelector(kind="NAME", value=tok)


def _parse_position(tok: str) -> Position:
    upper = tok.upper()
    if upper not in Position.__members__:
        raise OrderParseError(f"Posición inválida en orden táctica: '{tok}'.")
    return Position[upper]


class _ConditionParser:
    """Recursive-descent boolean parser for condition token lists."""

    def __init__(
        self,
        tokens: list[str],
        team_slots: dict[int, PlayerMatchState] | None,
        max_depth: int = MAX_AST_DEPTH,
    ) -> None:
        self.tokens = tokens
        self.pos = 0
        self.team_slots = team_slots
        self.max_depth = max_depth

    def parse(self) -> ConditionNode:
        if not self.tokens:
            raise OrderParseError("Falta condición después de 'IF'.")
        node = self._parse_or(depth=1)
        if self.pos < len(self.tokens):
            raise OrderParseError(f"Token inesperado en condición: '{self.tokens[self.pos]}'.")
        return node

    def _peek(self) -> str | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def _peek_upper(self) -> str | None:
        tok = self._peek()
        return tok.upper() if tok is not None else None

    def _consume(self) -> str:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def _parse_or(self, depth: int) -> ConditionNode:
        if depth > self.max_depth:
            raise OrderParseError(f"Profundidad máxima de expresión superada (>{self.max_depth}).")
        left = self._parse_and(depth)
        while self._peek_upper() == "OR":
            self._consume()
            right = self._parse_and(depth)
            left = BoolExprOr(left=left, right=right)
        return left

    def _parse_and(self, depth: int) -> ConditionNode:
        left = self._parse_unary(depth)
        while True:
            nxt = self._peek_upper()
            if nxt in ("AND", ","):
                self._consume()
                right = self._parse_unary(depth)
                left = BoolExprAnd(left=left, right=right)
            elif nxt is not None and nxt not in ("OR", ")"):
                # Implicit AND supports classic space-separated ESMS conditionals
                right = self._parse_unary(depth)
                left = BoolExprAnd(left=left, right=right)
            else:
                break
        return left

    def _parse_unary(self, depth: int) -> ConditionNode:
        if self._peek_upper() == "NOT":
            self._consume()
            return BoolExprNot(inner=self._parse_unary(depth + 1))
        return self._parse_primary(depth)

    def _parse_primary(self, depth: int) -> ConditionNode:
        if depth > self.max_depth:
            raise OrderParseError(f"Profundidad máxima de paréntesis superada (>{self.max_depth}).")
        tok = self._peek()
        if tok is None:
            raise OrderParseError("Expresión de condición incompleta.")
        if tok == "(":
            self._consume()
            expr = self._parse_or(depth + 1)
            if self._peek() != ")":
                raise OrderParseError("Falta paréntesis de cierre ')'.")
            self._consume()
            return expr
        return self._parse_atom()

    def _expect_op(self) -> str:
        tok = self._peek()
        if tok not in VALID_OPS:
            raise OrderParseError(f"Se esperaba operador (=, <, <=, >, >=, !=), recibido: '{tok}'.")
        return self._consume()

    def _expect_int(self, label: str, min_val: int | None = None, max_val: int | None = None) -> int:
        tok = self._peek()
        if tok is None:
            raise OrderParseError(f"Falta valor entero para {label}.")
        self._consume()
        try:
            val = int(tok)
        except ValueError as exc:
            raise OrderParseError(f"Valor entero inválido para {label}: '{tok}'.") from exc
        if min_val is not None and val < min_val:
            raise OrderParseError(f"{label} debe ser >= {min_val} (recibido {val}).")
        if max_val is not None and val > max_val:
            raise OrderParseError(f"{label} debe ser <= {max_val} (recibido {val}).")
        return val

    def _parse_atom(self) -> ConditionNode:
        kw = self._consume().upper()
        if kw == "MIN":
            op = self._expect_op()
            val = self._expect_int("MIN", min_val=1, max_val=130)
            return MinuteCondition(op=op, value=val)
        if kw == "SCORE":
            op = self._expect_op()
            val = self._expect_int("SCORE", min_val=-30, max_val=30)
            return ScoreCondition(op=op, value=val)
        if kw in ("YELLOW", "RED", "INJ"):
            if self._peek() is None:
                raise OrderParseError(f"Falta jugador o posición tras {kw}.")
            sel = _parse_selector(self._consume(), self.team_slots, allow_position=True)
            return CardOrInjuryEventCondition(kind=kw, target=sel)  # type: ignore[arg-type]
        if kw == "FITNESS":
            if self._peek() is None:
                raise OrderParseError("Falta jugador o posición tras FITNESS.")
            sel = _parse_selector(self._consume(), self.team_slots, allow_position=True)
            op = self._expect_op()
            val = self._expect_int("FITNESS", min_val=0, max_val=100)
            return FitnessCondition(target=sel, op=op, value=val)
        if kw in ("OPP_RED", "TEAM_RED"):
            op = self._expect_op()
            val = self._expect_int(kw, min_val=0, max_val=5)
            return RedCountCondition(scope=kw, op=op, value=val)  # type: ignore[arg-type]
        if kw == "ADDED_TIME":
            return AddedTimeCondition()
        if kw == "PHASE":
            op = self._expect_op()
            if op not in ("=", "=="):
                raise OrderParseError("PHASE solo admite operador '='.")
            if self._peek() is None:
                raise OrderParseError("Falta nombre de fase tras PHASE =.")
            return PhaseCondition(expected=self._consume())
        raise OrderParseError(f"Condición desconocida: '{kw}'.")


def parse_aggression_directive(raw_line: str) -> int | None:
    """Parse an unconditional `AGG <1..20>` directive line; return None if line is not AGG."""
    m = _AGG_DIRECTIVE_RE.match(raw_line.strip())
    if not m:
        return None
    val = int(m.group(1))
    if val < 1 or val > 20:
        raise OrderParseError(f"AGG debe estar entre 1 y 20 (recibido: {val}).")
    return val


def extract_team_aggression_from_orders(
    raw_orders: list[str], default_agg: int = 10
) -> tuple[int, list[str]]:
    """Separate bare `AGG <n>` directives from conditional orders and clamp [1, 20]."""
    eff_agg = max(1, min(20, int(default_agg)))
    remaining: list[str] = []
    for line in raw_orders:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parsed_agg = parse_aggression_directive(stripped)
        if parsed_agg is not None:
            eff_agg = parsed_agg
        else:
            remaining.append(line)
    return eff_agg, remaining


def parse_order_line(
    raw_line: str,
    tactics_matrix: TacticsMatrix,
    team_slots: dict[int, PlayerMatchState] | None = None,
) -> ConditionalRule:
    """Parse one conditional order line (or bare `AGG <1..20>` directive) into a ConditionalRule AST."""
    text = raw_line.strip()
    if not text:
        raise OrderParseError("Orden condicional vacía.")

    agg_val = parse_aggression_directive(text)
    if agg_val is not None:
        return ConditionalRule(
            raw_text=f"AGG {agg_val}",
            action=AggAction(new_aggression=agg_val),
            condition=AlwaysTrueCondition(),
            once=True,
        )

    tokens = _tokenize_order(text)
    if not tokens:
        raise OrderParseError("Orden condicional vacía.")

    once = False
    if tokens[0].upper() == "ONCE":
        once = True
        tokens = tokens[1:]
    if tokens and tokens[-1].upper() == "ONCE":
        once = True
        tokens = tokens[:-1]

    if_indices = [idx for idx, t in enumerate(tokens) if t.upper() == "IF"]
    if len(if_indices) != 1:
        raise OrderParseError(f"Toda orden debe contener exactamente una palabra clave 'IF': '{raw_line}'.")
    if_pos = if_indices[0]
    action_tokens = tokens[:if_pos]
    cond_tokens = tokens[if_pos + 1 :]
    if not action_tokens:
        raise OrderParseError(f"Falta acción antes de 'IF' en '{raw_line}'.")

    action = _parse_action(action_tokens, tactics_matrix, team_slots)
    condition = _ConditionParser(cond_tokens, team_slots, max_depth=MAX_AST_DEPTH).parse()
    return ConditionalRule(raw_text=text, action=action, condition=condition, once=once)


def _parse_action(
    tokens: list[str],
    tactics_matrix: TacticsMatrix,
    team_slots: dict[int, PlayerMatchState] | None,
) -> ActionNode:
    verb = tokens[0].upper()
    if verb == "TACTIC":
        if len(tokens) != 2:
            raise OrderParseError("TACTIC requiere <nueva_tactica>.")
        new_tact = tokens[1].upper()
        if not tactics_matrix.is_valid_tactic(new_tact):
            raise OrderParseError(f"Táctica desconocida: '{tokens[1]}'.")
        return TacticAction(new_tactic=new_tact)

    if verb == "CHANGEPOS":
        if len(tokens) != 3:
            raise OrderParseError("CHANGEPOS requiere <jugador|posicion> <nueva_posicion>.")
        target = _parse_selector(tokens[1], team_slots, allow_position=True)
        new_pos = _parse_position(tokens[2])
        if new_pos == Position.GK:
            raise OrderParseError("CHANGEPOS no permite mover a posición GK arbitrariamente.")
        return ChangePosAction(target=target, new_position=new_pos)

    if verb == "SUB":
        if len(tokens) != 4:
            raise OrderParseError("SUB requiere <saliente|posicion> <entrante> <nueva_posicion>.")
        out_target = _parse_selector(tokens[1], team_slots, allow_position=True)
        in_target = _parse_selector(tokens[2], team_slots, allow_position=False)
        new_pos = _parse_position(tokens[3])
        return SubAction(out_target=out_target, in_target=in_target, new_position=new_pos)

    if verb == "PK_TAKER":
        if len(tokens) != 2:
            raise OrderParseError("PK_TAKER requiere <jugador>.")
        target = _parse_selector(tokens[1], team_slots, allow_position=False)
        return PkTakerAction(target=target)

    if verb == "AGG":
        if len(tokens) != 2:
            raise OrderParseError("AGG requiere <nivel 1..20>.")
        try:
            agg_lvl = int(tokens[1])
        except ValueError as exc:
            raise OrderParseError(f"Nivel de AGG inválido: '{tokens[1]}'.") from exc
        if agg_lvl < 1 or agg_lvl > 20:
            raise OrderParseError(f"AGG debe estar entre 1 y 20 (recibido: {agg_lvl}).")
        return AggAction(new_aggression=agg_lvl)

    raise OrderParseError(f"Acción desconocida '{tokens[0]}'. Válidas: {', '.join(sorted(ORDER_ACTIONS))}.")


def parse_team_orders(
    raw_orders: list[str],
    tactics_matrix: TacticsMatrix,
    team_slots: dict[int, PlayerMatchState] | None = None,
) -> list[ConditionalRule]:
    """Parse all non-empty/non-comment order lines for a team enforcing MAX_RULES_PER_TEAM."""
    lines = [line for line in raw_orders if line.strip() and not line.strip().startswith("#")]
    if len(lines) > MAX_RULES_PER_TEAM:
        raise OrderParseError(
            f"Máximo {MAX_RULES_PER_TEAM} órdenes condicionales permitidas (recibidas: {len(lines)})."
        )
    return [parse_order_line(line, tactics_matrix, team_slots) for line in lines]
