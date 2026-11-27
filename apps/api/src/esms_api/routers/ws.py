"""WebSocket and SSE live match replay streaming with cursor reconnection (after_seq)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from esms_api.db.orm_models import Match, MatchEventRow
from esms_api.db.session import get_db, get_session_factory
from fastapi import APIRouter, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import HTTPConnection

router = APIRouter(tags=["streaming"])


def _parse_int_param(raw: str | None, default: int, *, minimum: int, maximum: int | None = None) -> int:
    try:
        val = int(raw) if raw is not None and raw != "" else default
    except (TypeError, ValueError):
        return default
    if val < minimum:
        val = minimum
    if maximum is not None and val > maximum:
        val = maximum
    return val


def _event_to_payload(row: MatchEventRow) -> dict[str, object]:
    return {
        "seq": row.seq,
        "phase": row.phase,
        "minute": row.minute,
        "added_minute": row.added_minute,
        "event_type": row.event_type,
        "team_abbr": row.team_abbr,
        "primary_player_id": row.primary_player_id,
        "primary_player_name": row.primary_player_name,
        "secondary_player_id": row.secondary_player_id,
        "secondary_player_name": row.secondary_player_name,
        "zone": row.zone,
        "xg": row.xg,
        "payload": row.payload_json,
        "commentary": row.commentary,
    }


@asynccontextmanager
async def _open_ws_session(conn: HTTPConnection) -> AsyncIterator[AsyncSession]:
    override = conn.app.dependency_overrides.get(get_db)
    if override is not None:
        agen = override()
        session = await anext(agen)
        try:
            yield session
        finally:
            await agen.aclose()
    else:
        factory = get_session_factory()
        async with factory() as session:
            yield session


@router.get("/api/matches/{match_id}/events/stream")
async def stream_match_events_sse(
    request: Request,
    match_id: str,
    after_seq: int = Query(default=0, ge=0),
    delay_ms: int = Query(default=150, ge=0, le=5000),
) -> StreamingResponse:
    """Stream persisted match timeline events over SSE starting strictly after `after_seq`."""
    async with _open_ws_session(request) as db:
        match_exists = (
            await db.execute(select(Match.id).where(Match.id == match_id))
        ).scalar_one_or_none()
        if match_exists is None:
            raise HTTPException(status_code=404, detail="Partido no encontrado.")

        rows = (
            await db.execute(
                select(MatchEventRow)
                .where(MatchEventRow.match_id == match_id, MatchEventRow.seq > after_seq)
                .order_by(MatchEventRow.seq)
            )
        ).scalars().all()
        serialized = [
            (row.seq, json.dumps(_event_to_payload(row), ensure_ascii=False)) for row in rows
        ]

    async def generator() -> AsyncIterator[str]:
        for seq_num, data in serialized:
            yield f"id: {seq_num}\nevent: match_event\ndata: {data}\n\n"
            if delay_ms > 0:
                await asyncio.sleep(delay_ms / 1000.0)
        yield f"event: stream_end\ndata: {json.dumps({'match_id': match_id})}\n\n"

    return StreamingResponse(generator(), media_type="text/event-stream")


@router.websocket("/api/ws/matches/{match_id}")
async def match_replay_ws(websocket: WebSocket, match_id: str) -> None:
    """Interactive WebSocket live match replay supporting after_seq reconnect & playback speed."""
    await websocket.accept()
    after_seq = _parse_int_param(websocket.query_params.get("after_seq"), 0, minimum=0)
    delay_ms = _parse_int_param(websocket.query_params.get("delay_ms"), 180, minimum=0, maximum=3000)
    paused = False

    async def _poll_control_frame(timeout_sec: float = 0.05) -> None:
        nonlocal paused, delay_ms
        try:
            msg_raw = await asyncio.wait_for(websocket.receive_text(), timeout=timeout_sec)
        except TimeoutError:
            return
        try:
            ctrl = json.loads(msg_raw)
        except json.JSONDecodeError:
            return
        if not isinstance(ctrl, dict):
            return
        if "pause" in ctrl:
            paused = bool(ctrl["pause"])
        if "delay_ms" in ctrl:
            try:
                delay_ms = max(0, min(3000, int(ctrl["delay_ms"])))
            except (TypeError, ValueError):
                pass

    try:
        while True:
            await _poll_control_frame(timeout_sec=0.05)

            if paused:
                await asyncio.sleep(0.15)
                continue

            match_status: str | None = None
            event_payloads: list[tuple[int, dict[str, object]]] = []
            async with _open_ws_session(websocket) as db:
                match = (await db.execute(select(Match).where(Match.id == match_id))).scalar_one_or_none()
                if match is None:
                    await websocket.send_json({"type": "error", "detail": "Partido no encontrado."})
                    await websocket.close(code=1008)
                    return
                match_status = match.status

                rows = (
                    await db.execute(
                        select(MatchEventRow)
                        .where(MatchEventRow.match_id == match_id, MatchEventRow.seq > after_seq)
                        .order_by(MatchEventRow.seq)
                    )
                ).scalars().all()
                event_payloads = [(r.seq, _event_to_payload(r)) for r in rows]

            if event_payloads:
                for seq_num, ev_data in event_payloads:
                    while paused:
                        await _poll_control_frame(timeout_sec=0.15)
                    await websocket.send_json({"type": "match_event", "event": ev_data})
                    after_seq = seq_num
                    if delay_ms > 0:
                        loop = asyncio.get_running_loop()
                        step_start = loop.time()
                        frames_read = 0
                        while not paused:
                            remaining = (step_start + delay_ms / 1000.0) - loop.time()
                            if remaining <= 0:
                                break
                            if frames_read < 4:
                                await _poll_control_frame(timeout_sec=remaining)
                                frames_read += 1
                            else:
                                await asyncio.sleep(remaining)
                                break
                if match_status in ("SIMULATED", "APPLIED"):
                    await websocket.send_json({"type": "stream_complete", "last_seq": after_seq})
                    break
            elif match_status in ("SIMULATED", "APPLIED"):
                await websocket.send_json({"type": "stream_complete", "last_seq": after_seq})
                break
            else:
                await asyncio.sleep(0.35)
    except WebSocketDisconnect:
        return
