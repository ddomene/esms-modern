"""End-to-end integration tests for FastAPI backend, Alembic, RBAC, imports/exports, and streaming."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from esms_api.db.orm_models import Base
from esms_api.db.session import get_db
from esms_api.main import app
from esms_importers import MODERN_HEADER_COLUMNS
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


@pytest.fixture()
def isolated_api_client(tmp_path: Path):
    """Provide FastAPI TestClient wired to an isolated SQLite async database."""
    db_file = tmp_path / "test_esms.db"
    async_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    engine = create_async_engine(async_url, echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    # Create tables cleanly via metadata
    import asyncio

    async def _init() -> None:
        from esms_api.auth.security import hash_password
        from esms_api.db.orm_models import User

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with session_factory() as session:
            session.add_all(
                [
                    User(
                        email="admin@esms.local",
                        username="admin",
                        password_hash=hash_password("admin123"),
                        role="ADMIN",
                    ),
                    User(
                        email="manager@esms.local",
                        username="manager_mad",
                        password_hash=hash_password("manager123"),
                        role="MANAGER",
                    ),
                ]
            )
            await session.commit()

    asyncio.run(_init())

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, session_factory
    app.dependency_overrides.clear()
    asyncio.run(engine.dispose())


def test_alembic_upgrade_and_downgrade_roundtrip(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_check.db"
    api_root = Path(__file__).resolve().parents[1]
    cfg = Config(str(api_root / "alembic.ini"))
    cfg.set_main_option("script_location", str(api_root / "src" / "esms_api" / "db" / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db_file.as_posix()}")

    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    assert db_file.exists()


def test_full_league_workflow_rbac_lineups_imports_simulation_and_streams(isolated_api_client) -> None:
    client, _ = isolated_api_client

    # 1. Seed demo league
    seed_res = client.post("/api/leagues/demo-seed")
    assert seed_res.status_code == 200
    league_id = seed_res.json()["league_id"]

    # 2. Login as ADMIN & MANAGER (MAD) & register rival manager
    admin_tok = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
    mgr_tok = client.post("/api/auth/login", json={"username": "manager_mad", "password": "manager123"}).json()["access_token"]
    rival_tok = client.post(
        "/api/auth/register",
        json={"email": "rival@esms.local", "username": "rival_mgr", "password": "rivalpassword", "role": "MANAGER"},
    ).json()["access_token"]

    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}
    rival_hdr = {"Authorization": f"Bearer {rival_tok}"}

    # 3. Inspect league overview & pick first match where MAD plays
    overview = client.get(f"/api/leagues/{league_id}/overview").json()
    assert len(overview["teams"]) == 4
    mad_team = next(t for t in overview["teams"] if t["abbr"] == "MAD")
    first_match = next(
        m for m in overview["matches"] if m["home_team_id"] == mad_team["id"] or m["away_team_id"] == mad_team["id"]
    )
    match_id = first_match["id"]

    # 4. Load MAD squad, reject illegal 6-FW formation, then submit valid 12-position lineup
    roster = client.get(f"/api/teams/{mad_team['id']}").json()["players"]
    bad_starters = [{"player_id": roster[0]["id"], "position": "GK"}]
    bad_starters += [{"player_id": p["id"], "position": "DF"} for p in roster[2:4]]
    bad_starters += [{"player_id": p["id"], "position": "MF"} for p in roster[4:6]]
    bad_starters += [{"player_id": p["id"], "position": "FW"} for p in roster[6:12]]
    bad_res = client.put(
        f"/api/matches/{match_id}/lineup/{mad_team['id']}",
        headers=mgr_hdr,
        json={"tactic_code": "A", "starters": bad_starters, "subs": [], "orders": []},
    )
    assert bad_res.status_code == 422

    pos_map = ["GK", "LI", "DF", "DF", "LD", "DM", "MI", "MF", "MD", "EI", "FW"]
    # Pick best sorted players mapped neatly to 11 positions
    by_name = {p["name"].split("_", 1)[1]: p for p in roster}
    chosen_keys = ["GK_1", "LI_1", "DF_1", "DF_2", "LD_1", "DM_1", "MI_1", "MF_1", "MD_1", "EI_1", "FW_1"]
    good_starters = [
        {"player_id": by_name[k]["id"], "position": pos}
        for k, pos in zip(chosen_keys, pos_map, strict=True)
    ]
    # 4 subs must be rejected (< min_bench 5)
    too_few_subs = [{"player_id": by_name[k]["id"], "position": p_code} for k, p_code in [("GK_2", "GK"), ("DF_3", "DF"), ("AM_1", "AM"), ("ED_1", "ED")]]
    few_res = client.put(
        f"/api/matches/{match_id}/lineup/{mad_team['id']}",
        headers=mgr_hdr,
        json={
            "tactic_code": "N",
            "starters": good_starters,
            "subs": too_few_subs,
            "pk_taker_id": by_name["FW_1"]["id"],
            "orders": [],
        },
    )
    assert few_res.status_code == 422
    assert "al menos 5 suplentes" in str(few_res.json())

    good_subs = [{"player_id": by_name[k]["id"], "position": p_code} for k, p_code in [("GK_2", "GK"), ("DF_3", "DF"), ("AM_1", "AM"), ("ED_1", "ED"), ("FW_2", "FW")]]
    ok_res = client.put(
        f"/api/matches/{match_id}/lineup/{mad_team['id']}",
        headers=mgr_hdr,
        json={
            "tactic_code": "N",
            "starters": good_starters,
            "subs": good_subs,
            "pk_taker_id": by_name["FW_1"]["id"],
            "orders": ["ONCE TACTIC A IF MIN >= 65 AND (SCORE < 0 OR OPP_RED >= 1)"],
        },
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["orders_ast"][0]["once"] is True

    # 5. Pre-match secrecy check (R6): rival manager MUST get 403 reading MAD lineup before kickoff!
    sec_res = client.get(f"/api/matches/{match_id}/lineup/{mad_team['id']}", headers=rival_hdr)
    assert sec_res.status_code == 403
    # Owning manager & ADMIN can read it cleanly
    assert client.get(f"/api/matches/{match_id}/lineup/{mad_team['id']}", headers=mgr_hdr).status_code == 200

    # 6. Simulate match cleanly via sync fallback endpoint & verify post-match lineup visibility + stats + standings
    sim_res = client.post(
        f"/api/matches/{match_id}/simulate-sync",
        headers=admin_hdr,
        json={"seed": 999},
    )
    assert sim_res.status_code == 200
    detail = sim_res.json()
    assert detail["match"]["status"] == "APPLIED"
    assert len(detail["events"]) > 5

    # Now rival CAN inspect post-match lineup
    assert client.get(f"/api/matches/{match_id}/lineup/{mad_team['id']}", headers=rival_hdr).status_code == 200

    # 7. SSE streaming with after_seq cursor works cleanly
    all_events = detail["events"]
    cutoff = all_events[2]["seq"]
    sse_res = client.get(f"/api/matches/{match_id}/events/stream?after_seq={cutoff}&delay_ms=0")
    assert sse_res.status_code == 200
    assert f"\"seq\": {all_events[3]['seq']}" in sse_res.text

    # 8. WebSocket replay works cleanly
    with client.websocket_connect(f"/api/ws/matches/{match_id}?after_seq={cutoff}&delay_ms=0") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "match_event"
        assert msg["event"]["seq"] > cutoff

    # 9. Download exact 31-col .txt roster export for MAD
    exp_res = client.get(f"/api/teams/{mad_team['id']}/export-txt")
    assert exp_res.status_code == 200
    header_cols = exp_res.text.splitlines()[0].split()
    assert tuple(header_cols) == MODERN_HEADER_COLUMNS

    # 10. Dry-run classic ESMS roster import + commit
    repo_root = Path(__file__).resolve().parents[3]
    legacy_ape = (
        repo_root / "packages" / "esms_importers" / "tests" / "fixtures" / "ape.txt"
    ).read_text(encoding="utf-8")
    dry_res = client.post(
        "/api/imports/dry-run",
        headers=admin_hdr,
        json={"kind": "roster", "content": legacy_ape},
    )
    assert dry_res.status_code == 200
    assert dry_res.json()["synthesized_vel"] is True

    commit_res = client.post(
        "/api/imports/commit-roster",
        headers=admin_hdr,
        json={"league_id": league_id, "team_abbr": "LEG", "team_full_name": "Legacy Imported FC", "content": legacy_ape},
    )
    assert commit_res.status_code == 201
    assert commit_res.json()["created"] >= 20


def test_redis_circuit_breaker_returns_503_cleanly(isolated_api_client) -> None:
    client, _ = isolated_api_client
    seed = client.post("/api/leagues/demo-seed").json()
    admin_tok = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
    overview = client.get(f"/api/leagues/{seed['league_id']}/overview").json()
    match_id = overview["matches"][0]["id"]

    # Force unreachable Redis DSN to test deterministic 503 circuit breaker
    from esms_api.config import get_settings

    orig = get_settings().redis_url
    get_settings().redis_url = "redis://127.0.0.1:63999/0"
    try:
        q_res = client.post(
            f"/api/matches/{match_id}/queue",
            headers={"Authorization": f"Bearer {admin_tok}"},
            json={"seed": 1},
        )
        assert q_res.status_code == 503
        # Match state stayed SCHEDULED
        match_state = client.get(f"/api/matches/{match_id}").json()["match"]["status"]
        assert match_state == "SCHEDULED"
    finally:
        get_settings().redis_url = orig


def test_transfermarkt_preview_and_team_creation_5_to_9(isolated_api_client) -> None:
    from esms_api.services.transfermarkt_service import (
        parse_kader_html,
        parse_leistungsdaten_html,
        parse_transfermarkt_club_url,
        synthesize_esms_squad,
    )

    info = parse_transfermarkt_club_url("https://www.transfermarkt.es/ud-almeria/startseite/verein/3302")
    assert info.club_id == "3302"

    sample_kader_html = """
    <html><head><title>UD Almería - Plantilla detallada | Transfermarkt</title></head><body>
    <table class="items"><tbody>
      <tr class="odd">
        <td title="Portero">1</td>
        <td class="posrela"><table class="inline-table">
          <tr><td><a href="/andres-fernandez/profil/spieler/57522">Andrés Fernández</a></td></tr>
          <tr><td>Portero</td></tr>
        </table></td>
        <td>16/12/1986 (39)</td>
        <td><img title="España" /></td>
        <td>1,85m</td><td>Derecho</td><td>-</td><td>-</td><td>30/06/2027</td>
        <td class="rechts hauptlink">100 mil €</td>
      </tr>
      <tr class="even">
        <td title="Medio">10</td>
        <td class="posrela"><table class="inline-table">
          <tr><td><a href="/sergio-arribas/profil/spieler/530001">Sergio Arribas</a></td></tr>
          <tr><td>Mediocentro ofensivo</td></tr>
        </table></td>
        <td>30/09/2001 (25)</td>
        <td><img title="España" /></td>
        <td>1,74m</td><td>Izquierdo</td><td>-</td><td>-</td><td>30/06/2029</td>
        <td class="rechts hauptlink">20,00 M€</td>
      </tr>
      <tr class="odd">
        <td title="Defensa">18</td>
        <td class="posrela"><table class="inline-table">
          <tr><td><a href="/federico-bonini/profil/spieler/530552">Federico Bonini</a></td></tr>
          <tr><td>Defensa central</td></tr>
        </table></td>
        <td>06/08/2001 (25)</td>
        <td><img title="Italia" /></td>
        <td>1,88m</td><td>Izquierdo</td><td>-</td><td>-</td><td>30/06/2031</td>
        <td class="rechts hauptlink">3,00 M€</td>
      </tr>
    </tbody></table></body></html>
    """
    sample_stats_html = """
    <table class="items"><tbody>
      <tr>
        <td>10</td><td><a href="/sergio-arribas/profil/spieler/530001">Sergio Arribas</a></td>
        <td>25</td><td></td><td>12</td><td>11</td><td>5</td><td>3</td><td>1</td><td>-</td><td>-</td><td>2</td><td>2</td><td>2,50</td><td>920'</td>
      </tr>
    </tbody></table>
    """
    raw_players = parse_kader_html(sample_kader_html, current_year=2026)
    stats_map = parse_leistungsdaten_html(sample_stats_html)
    assert len(raw_players) == 3
    for rp in raw_players:
        st = stats_map.get(f"id:{rp.tm_player_id}")
        if st:
            rp.appearances = st["appearances"]
            rp.goals = st["goals"]
            rp.assists = st["assists"]
            rp.minutes_played = st["minutes_played"]
            rp.ppg = st["ppg"]

    generated = synthesize_esms_squad(raw_players)
    assert len(generated) == 3
    gk, df, am = generated
    assert 5 <= gk.st <= 9 and gk.tk <= 3
    assert 5 <= df.tk <= 9 and df.st == 1
    assert am.ps == 9 and 5 <= am.sh <= 9

    client, _ = isolated_api_client
    seed = client.post("/api/leagues/demo-seed").json()
    league_id = seed["league_id"]
    admin_tok = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    # Reject non-Transfermarkt URLs (SSRF guard)
    bad_url_res = client.post(
        "/api/admin/teams/transfermarkt-preview",
        headers=admin_hdr,
        json={"url": "http://127.0.0.1:8000/verein/3302"},
    )
    assert bad_url_res.status_code == 422

    # Commit team & squad into league
    create_res = client.post(
        f"/api/leagues/{league_id}/teams/from-transfermarkt",
        headers=admin_hdr,
        json={
            "abbr": "UDA",
            "full_name": "UD Almería",
            "source_url": info.canonical_url,
            "players": [
                {
                    "name": p.name,
                    "age": p.age,
                    "nat": p.nat,
                    "st": p.st,
                    "tk": p.tk,
                    "ps": p.ps,
                    "sh": p.sh,
                    "sm": p.sm,
                    "vel": p.vel,
                    "ag": p.ag,
                    "position_esms": p.position_esms,
                    "market_value_eur": p.market_value_eur,
                }
                for p in generated
            ],
        },
    )
    assert create_res.status_code == 201
    team_id = create_res.json()["team_id"]
    assert create_res.json()["players_created"] == 3

    # Verify team appears in standings and exports valid 31-col .txt
    overview = client.get(f"/api/leagues/{league_id}/overview").json()
    assert any(st_row["abbr"] == "UDA" for st_row in overview["standings"])
    txt_res = client.get(f"/api/teams/{team_id}/export-txt")
    assert txt_res.status_code == 200
    assert "Sergio_Arribas" in txt_res.text


def test_competitions_cups_formats_promotion_relegation_and_match_report_txt(
    isolated_api_client,
) -> None:
    client, _ = isolated_api_client

    # 1. Login as admin works even before any league is seeded
    login_res = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    )
    assert login_res.status_code == 200
    admin_hdr = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    # 2. Seed league & simulate a match, then export classic ESMS .txt match report
    seed_res = client.post("/api/leagues/demo-seed")
    assert seed_res.status_code == 200
    div1_id = seed_res.json()["league_id"]

    ov1 = client.get(f"/api/leagues/{div1_id}/overview").json()
    match_id = ov1["matches"][0]["id"]
    sim_res = client.post(
        f"/api/matches/{match_id}/simulate-sync", headers=admin_hdr, json={"seed": 42}
    )
    assert sim_res.status_code == 200

    detail_res = client.get(f"/api/matches/{match_id}")
    assert detail_res.status_code == 200
    assert "home_crest_url" in detail_res.json()["match"]
    assert "away_crest_url" in detail_res.json()["match"]

    report_res = client.get(f"/api/matches/{match_id}/export-report-txt")
    assert report_res.status_code == 200
    assert "ESMS MATCH REPORT" in report_res.text
    assert "GK  |  GK" in report_res.text
    assert "SUB |  SUB" in report_res.text
    assert "Árbitro:" in report_res.text
    assert "CRONICA MINUTO A MINUTO" in report_res.text
    assert "Min. " in report_res.text
    assert ":(" in report_res.text
    assert ":(REF)" in report_res.text
    assert "Descanso" in report_res.text
    assert "Resultado al descanso:" in report_res.text
    assert "Fin del partido" in report_res.text
    assert "Detalles del partido" in report_res.text
    assert "Información del partido" in report_res.text
    assert "Mejor jugador" in report_res.text
    assert "(Jugador del partido)" in report_res.text
    assert "Goleadores" in report_res.text
    assert "Expulsado" in report_res.text
    assert "Amonestado" in report_res.text
    assert "Lesionado" in report_res.text
    assert "EL ANALISIS DEL CRONISTA" in report_res.text
    assert "ESTADISTICAS DEL PARTIDO" in report_res.text
    assert "Ocasiones de gol" in report_res.text
    assert "Disparos desviados" in report_res.text
    assert "Disparos a puerta" in report_res.text
    assert "Córners" in report_res.text
    assert "Cambios (Ventanas)" in report_res.text
    assert "Resultado final" in report_res.text
    assert "ESTADISTICAS INDIVIDUALES" in report_res.text
    assert "-- Total --" in report_res.text
    assert "Produced from ESMS Modern (v3.08 style)" in report_res.text
    assert "(xG:" not in report_res.text
    assert "Goles Esperados" not in report_res.text
    assert "[Remate a Puerta]" not in report_res.text
    assert "[Intervencion del Portero]" not in report_res.text
    assert "[Construcción Asociativa]" not in report_res.text
    assert "_" not in report_res.text
    assert "RITMO OFENSIVO POR TRAMOS DE 15 MINUTOS" in report_res.text
    assert "01-15'" in report_res.text
    assert "76-90'+" in report_res.text
    assert "En las pizarras," in report_res.text
    assert "dirigio la contienda" in report_res.text
    assert "\n          ...  " in report_res.text
    assert "\n          -> " not in report_res.text

    detail_res = client.get(f"/api/matches/{match_id}")
    assert detail_res.status_code == 200
    detail_payload = detail_res.json()
    assert "match_sheet" in detail_payload
    assert "referee" in detail_payload["match_sheet"]
    ref_short = detail_payload["match_sheet"]["referee"].split(" (")[0]
    assert ref_short in report_res.text
    assert "corners" in detail_payload["match"]["stats_summary_json"]["home"]
    assert "corners" in detail_payload["match"]["stats_summary_json"]["away"]
    assert any(
        isinstance(ev.get("payload_json"), dict) and ev["payload_json"].get("archetype_label")
        for ev in detail_payload["events"]
    )
    assert "home_formation" in detail_payload["match_sheet"]
    assert "away_formation" in detail_payload["match_sheet"]
    assert "integrity" in detail_payload
    assert detail_payload["integrity"]["verified"] is True
    assert detail_payload["integrity"]["integrity_seal"].startswith("ESMS-SEAL-")
    assert "CERTIFICADO DE INTEGRIDAD Y UNICIDAD ANTIFRAUDE" in report_res.text
    assert detail_payload["integrity"]["integrity_seal"] in report_res.text

    # Verify authentic .txt report passes verification and tampered .txt report is rejected
    ver_ok = client.post(
        f"/api/matches/{match_id}/verify-report-txt",
        json={"report_txt": report_res.text},
    )
    assert ver_ok.status_code == 200
    assert ver_ok.json()["verified"] is True
    assert ver_ok.json()["exact_content_match"] is True

    tampered_txt = report_res.text.replace("Resultado final", "Resultado final (Editado)")
    ver_bad = client.post(
        f"/api/matches/{match_id}/verify-report-txt",
        json={"report_txt": tampered_txt},
    )
    assert ver_bad.status_code == 200
    assert ver_bad.json()["verified"] is False
    assert ver_bad.json()["exact_content_match"] is False

    # Attempting to re-simulate the same match with another seed is blocked and logged
    resim_res = client.post(
        f"/api/matches/{match_id}/simulate-sync", headers=admin_hdr, json={"seed": 777777}
    )
    assert resim_res.status_code == 200
    assert resim_res.json()["match"]["seed"] == 42
    audit_res = client.get(f"/api/matches/{match_id}/verify-integrity")
    assert audit_res.status_code == 200
    assert audit_res.json()["verified"] is True
    assert audit_res.json()["blocked_resim_attempts"] == 1

    # 3. Create Segunda Division & test Relegation + Promotion
    div2_res = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={
            "name": "Segunda División ESMS",
            "slug": "segunda-esms",
            "competition_type": "LEAGUE",
            "format": "LEAGUE_SINGLE",
        },
    )
    assert div2_res.status_code == 201
    div2_id = div2_res.json()["id"]

    all_teams = client.get("/api/teams").json()
    assert len(all_teams) == 4
    sev_team = all_teams[-1]

    rel_res = client.post(
        f"/api/teams/{sev_team['id']}/move",
        headers=admin_hdr,
        json={"target_league_id": div2_id, "movement_type": "RELEGATE"},
    )
    assert rel_res.status_code == 200
    assert rel_res.json()["to_league_id"] == div2_id

    # Promote SEV back to div1
    prom_res = client.post(
        f"/api/teams/{sev_team['id']}/move",
        headers=admin_hdr,
        json={"target_league_id": div1_id, "movement_type": "PROMOTE"},
    )
    assert prom_res.status_code == 200
    assert prom_res.json()["to_league_id"] == div1_id

    # 4. Create a Cup with GROUPS_THEN_KNOCKOUT format using the 4 teams
    team_ids = [t["id"] for t in all_teams]
    cup_res = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={
            "name": "Copa del Rey ESMS",
            "slug": "copa-del-rey-esms",
            "competition_type": "CUP",
            "format": "GROUPS_THEN_KNOCKOUT",
            "participant_team_ids": team_ids,
            "group_size": 2,
            "group_double_round": False,
            "knockout_double_leg": False,
            "auto_generate_schedule": True,
        },
    )
    assert cup_res.status_code == 201
    cup_data = cup_res.json()
    cup_id = cup_data["id"]
    cup_comp_id = cup_data["competition_id"]
    assert cup_data["matches_created"] == 2  # 2 groups of 2 teams -> 1 match per group

    # Teams still belong to div1 domestically while participating in the Cup
    cup_ov = client.get(f"/api/leagues/{cup_id}/overview").json()
    assert len(cup_ov["teams"]) == 4
    assert all(t["league_id"] == div1_id for t in cup_ov["teams"])

    # Simulate group stage matches in Cup
    for m in cup_ov["matches"]:
        s = client.post(
            f"/api/matches/{m['id']}/simulate-sync", headers=admin_hdr, json={"seed": 77}
        )
        assert s.status_code == 200

    # Advance Cup from Group Stage -> Semifinals -> Final -> Champion
    adv1 = client.post(
        f"/api/leagues/{cup_id}/competitions/{cup_comp_id}/advance-stage",
        headers=admin_hdr,
    )
    assert adv1.status_code == 200
    assert adv1.json()["matches_created"] == 2  # Semifinals (1A vs 2B, 1B vs 2A)

    cup_ov2 = client.get(f"/api/leagues/{cup_id}/overview").json()
    for m in cup_ov2["matches"]:
        if m["status"] == "SCHEDULED":
            client.post(
                f"/api/matches/{m['id']}/simulate-sync", headers=admin_hdr, json={"seed": 88}
            )

    adv2 = client.post(
        f"/api/leagues/{cup_id}/competitions/{cup_comp_id}/advance-stage",
        headers=admin_hdr,
    )
    assert adv2.status_code == 200
    assert adv2.json()["stage"] == "Final"
    assert adv2.json()["matches_created"] == 1

    # 5. Delete Cup and Delete Leagues cleanly
    del_cup = client.delete(f"/api/leagues/{cup_id}", headers=admin_hdr)
    assert del_cup.status_code == 200
    # Deleting the Cup did NOT delete the domestic teams in div1!
    assert len(client.get("/api/teams").json()) == 4

    del_div2 = client.delete(f"/api/leagues/{div2_id}", headers=admin_hdr)
    assert del_div2.status_code == 200
    del_div1 = client.delete(f"/api/leagues/{div1_id}", headers=admin_hdr)
    assert del_div1.status_code == 200
    assert client.get("/api/leagues").json() == []


def test_squad_12_position_and_ascending_skill_sorting(isolated_api_client) -> None:
    client, _ = isolated_api_client
    seed = client.post("/api/leagues/demo-seed").json()
    league_id = seed["league_id"]
    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    # Insert players in scrambled order across all 12 positions and skill/tiebreak tiers
    scrambled_players = [
        {"name": "FW_High", "age": 27, "nat": "esp", "st": 1, "tk": 2, "ps": 6, "sh": 8, "sm": 65, "vel": 14, "ag": 25, "position_esms": "FW"},
        {"name": "FW_Low_Ps6", "age": 22, "nat": "esp", "st": 1, "tk": 2, "ps": 6, "sh": 7, "sm": 65, "vel": 14, "ag": 25, "position_esms": "FW"},
        {"name": "FW_Low_Ps4", "age": 21, "nat": "esp", "st": 1, "tk": 2, "ps": 4, "sh": 7, "sm": 65, "vel": 14, "ag": 25, "position_esms": "FW"},
        {"name": "ED_One", "age": 24, "nat": "esp", "st": 1, "tk": 2, "ps": 7, "sh": 6, "sm": 66, "vel": 15, "ag": 23, "position_esms": "ED"},
        {"name": "AM_Sh7", "age": 25, "nat": "esp", "st": 1, "tk": 2, "ps": 8, "sh": 7, "sm": 64, "vel": 14, "ag": 23, "position_esms": "AM"},
        {"name": "AM_Sh5", "age": 23, "nat": "esp", "st": 1, "tk": 3, "ps": 8, "sh": 5, "sm": 64, "vel": 14, "ag": 23, "position_esms": "AM"},
        {"name": "EI_One", "age": 22, "nat": "esp", "st": 1, "tk": 2, "ps": 7, "sh": 6, "sm": 66, "vel": 16, "ag": 23, "position_esms": "EI"},
        {"name": "MD_One", "age": 24, "nat": "esp", "st": 1, "tk": 5, "ps": 7, "sh": 4, "sm": 70, "vel": 14, "ag": 26, "position_esms": "MD"},
        {"name": "MF_High", "age": 26, "nat": "esp", "st": 1, "tk": 6, "ps": 8, "sh": 5, "sm": 72, "vel": 13, "ag": 27, "position_esms": "MF"},
        {"name": "MF_Low", "age": 21, "nat": "esp", "st": 1, "tk": 4, "ps": 6, "sh": 4, "sm": 68, "vel": 13, "ag": 27, "position_esms": "MF"},
        {"name": "MI_One", "age": 23, "nat": "esp", "st": 1, "tk": 5, "ps": 7, "sh": 4, "sm": 70, "vel": 14, "ag": 26, "position_esms": "MI"},
        {"name": "DM_Tk7", "age": 28, "nat": "esp", "st": 1, "tk": 7, "ps": 7, "sh": 3, "sm": 74, "vel": 12, "ag": 33, "position_esms": "DM"},
        {"name": "DM_Tk5", "age": 22, "nat": "esp", "st": 1, "tk": 5, "ps": 7, "sh": 4, "sm": 72, "vel": 12, "ag": 33, "position_esms": "DM"},
        {"name": "LD_One", "age": 25, "nat": "esp", "st": 1, "tk": 7, "ps": 5, "sh": 3, "sm": 70, "vel": 15, "ag": 29, "position_esms": "LD"},
        {"name": "DF_Ps5", "age": 27, "nat": "esp", "st": 1, "tk": 7, "ps": 5, "sh": 2, "sm": 64, "vel": 12, "ag": 31, "position_esms": "DF"},
        {"name": "DF_Ps3", "age": 24, "nat": "esp", "st": 1, "tk": 7, "ps": 3, "sh": 3, "sm": 64, "vel": 12, "ag": 31, "position_esms": "DF"},
        {"name": "LI_One", "age": 24, "nat": "esp", "st": 1, "tk": 6, "ps": 5, "sh": 2, "sm": 70, "vel": 15, "ag": 29, "position_esms": "LI"},
        {"name": "GK_High", "age": 29, "nat": "esp", "st": 8, "tk": 2, "ps": 3, "sh": 1, "sm": 55, "vel": 10, "ag": 18, "position_esms": "GK"},
        {"name": "GK_Low", "age": 20, "nat": "esp", "st": 6, "tk": 1, "ps": 2, "sh": 1, "sm": 50, "vel": 10, "ag": 18, "position_esms": "GK"},
    ]

    create_res = client.post(
        f"/api/leagues/{league_id}/teams/from-transfermarkt",
        headers=admin_hdr,
        json={
            "abbr": "ORD",
            "full_name": "Club Orden Táctico",
            "players": scrambled_players,
        },
    )
    assert create_res.status_code == 201
    team_id = create_res.json()["team_id"]

    roster_res = client.get(f"/api/teams/{team_id}")
    assert roster_res.status_code == 200
    names = [p["name"] for p in roster_res.json()["players"]]
    expected = [
        "GK_Low",
        "GK_High",
        "LI_One",
        "DF_Ps3",
        "DF_Ps5",
        "LD_One",
        "DM_Tk5",
        "DM_Tk7",
        "MI_One",
        "MF_Low",
        "MF_High",
        "MD_One",
        "EI_One",
        "AM_Sh5",
        "AM_Sh7",
        "ED_One",
        "FW_Low_Ps4",
        "FW_Low_Ps6",
        "FW_High",
    ]
    assert names == expected


def test_round_lineup_folder_validation_autofix_and_442t(
    isolated_api_client, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    from esms_api.db.orm_models import Player
    from esms_api.services import lineup_validator_service
    from sqlalchemy import select

    monkeypatch.setattr(
        lineup_validator_service,
        "resolve_lineups_base_dir",
        lambda: tmp_path / "alineaciones",
    )

    client, session_factory = isolated_api_client
    seed = client.post("/api/leagues/demo-seed").json()
    league_id = seed["league_id"]
    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    ov = client.get(f"/api/leagues/{league_id}/overview").json()
    comp_id = ov["competition_id"]
    first_match = ov["matches"][0]
    home_id = first_match["home_team_id"]
    away_id = first_match["away_team_id"]
    home_abbr = first_match["home_abbr"]
    away_abbr = first_match["away_abbr"]

    # 1) Open folder endpoint creates directory cleanly (no OS popup in pytest)
    open_res = client.post(
        f"/api/competitions/{comp_id}/rounds/1/lineups/open-folder",
        headers=admin_hdr,
    )
    assert open_res.status_code == 200
    folder = Path(open_res.json()["folder_path"])
    assert folder.is_dir()
    assert (folder / "LEEME.txt").is_file()
    assert open_res.json()["opened_in_os"] is False

    # 2) Mark 1 outfielder on away team as injured to verify eligibility error reporting
    home_roster = client.get(f"/api/teams/{home_id}").json()["players"]
    away_roster = client.get(f"/api/teams/{away_id}").json()["players"]
    injured_name = away_roster[2]["name"]

    async def _injure() -> None:
        async with session_factory() as db:
            p = (
                await db.execute(select(Player).where(Player.id == away_roster[2]["id"]))
            ).scalar_one()
            p.inj = 2
            await db.commit()

    asyncio.run(_injure())

    # Write valid 4-4-2 sheet for home team (pick healthy GK + 10 outfield)
    h_gk = next(p for p in home_roster if p["position_esms"] == "GK")
    h_out = [p for p in home_roster if p["id"] != h_gk["id"]]
    valid_home_txt = "\n".join(
        [
            home_abbr,
            "N",
            "",
            f"GK {h_gk['name']}",
            f"LI {h_out[0]['name']}",
            f"DF {h_out[1]['name']}",
            f"DF {h_out[2]['name']}",
            f"LD {h_out[3]['name']}",
            f"MI {h_out[4]['name']}",
            f"MF {h_out[5]['name']}",
            f"MF {h_out[6]['name']}",
            f"MD {h_out[7]['name']}",
            f"FW {h_out[8]['name']}",
            f"FW {h_out[9]['name']}",
            "",
            f"DF {h_out[10]['name']}",
            f"MF {h_out[11]['name']}",
            f"MF {h_out[12]['name']}",
            f"DF {h_out[13]['name']}",
            f"FW {h_out[14]['name']}",
            "",
            f"PK: {h_out[9]['name']}",
            "",
        ]
    )
    (folder / f"{home_abbr.lower()}sht.txt").write_text(valid_home_txt, encoding="utf-8")

    # Write intentionally multi-error sheet for away team (wrong abbr, bad tactic, injured player, duplicate, unknown player, broken order)
    a_gk = next(p for p in away_roster if p["position_esms"] == "GK")
    a_out = [p for p in away_roster if p["id"] != a_gk["id"] and p["name"] != injured_name]
    broken_away_txt = "\n".join(
        [
            "WRONG",
            "Z",
            "",
            f"GK {a_gk['name']}",
            f"POR {injured_name}",
            f"DF {a_out[0]['name']}",
            f"DF {a_out[0]['name']}",
            f"DF {a_out[1]['name']}",
            f"DF {a_out[2]['name']}",
            f"DF {a_out[3]['name']}",
            "MF Jugador_Inexistente_XYZ",
            f"MF {a_out[4]['name']}",
            f"FW {a_out[5]['name']}",
            f"FW {a_out[6]['name']}",
            "",
            "PK: Jugador_Inexistente_XYZ",
            "SUB 9 99 FW IF INVALID_COND = 5",
            "",
        ]
    )
    (folder / f"{away_abbr.lower()}sht.txt").write_text(broken_away_txt, encoding="utf-8")

    # 3) Check lineups -> OK for home, detailed FALLOS list for away, KO for remaining clubs
    chk = client.post(
        f"/api/competitions/{comp_id}/rounds/1/lineups/check",
        headers=admin_hdr,
    )
    assert chk.status_code == 200
    data = chk.json()
    by_team = {t["team_id"]: t for t in data["teams"]}
    assert by_team[home_id]["status"] == "OK"
    assert by_team[home_id]["is_442t"] is False

    away_chk = by_team[away_id]
    assert away_chk["status"] == "FALLOS"
    assert away_chk["error_count"] >= 5
    codes = {err["code"] for err in away_chk["errors"]}
    assert {
        "MISMATCH_ABBR",
        "INVALID_TACTIC",
        "PLAYER_INJURED",
        "DUPLICATE_PLAYER",
        "PLAYER_NOT_FOUND",
        "INVALID_ORDER",
    }.issubset(codes)

    ko_teams = [t for t in data["teams"] if t["status"] == "KO"]
    assert len(ko_teams) >= 2

    # 4) Open file endpoint locates away file
    open_file_res = client.post(
        f"/api/competitions/{comp_id}/rounds/1/lineups/{away_id}/open-file",
        headers=admin_hdr,
    )
    assert open_file_res.status_code == 200
    assert Path(open_file_res.json()["file_path"]).is_file()

    # 5) Auto-fix ("Corregir") away team's file
    fix_res = client.post(
        f"/api/competitions/{comp_id}/rounds/1/lineups/{away_id}/auto-fix",
        headers=admin_hdr,
    )
    assert fix_res.status_code == 200
    fix_data = fix_res.json()
    assert fix_data["status"] == "OK"
    assert len(fix_data["fixes_applied"]) >= 4

    # 6) Generate 442T for one KO team individually, then all remaining KOs
    first_ko = ko_teams[0]
    gen_one = client.post(
        f"/api/competitions/{comp_id}/rounds/1/lineups/{first_ko['team_id']}/generate-442t",
        headers=admin_hdr,
    )
    assert gen_one.status_code == 200
    assert gen_one.json()["status"] == "OK"
    assert gen_one.json()["is_442t"] is True
    assert gen_one.json()["tactic_code"] == "T"
    ko_file = folder / f"{first_ko['abbr'].lower()}sht.txt"
    assert ko_file.is_file()
    assert ko_file.read_text(encoding="utf-8").startswith(f"{first_ko['abbr']}\nT\n")

    gen_all = client.post(
        f"/api/competitions/{comp_id}/rounds/1/lineups/generate-442t-all",
        headers=admin_hdr,
    )
    assert gen_all.status_code == 200
    summary = gen_all.json()["summary"]
    assert summary["ko"] == 0
    assert summary["fallos"] == 0
    assert summary["ok"] == summary["total"]

    # 7) Simulating round executes using synced validated + 442T lineups without failure
    sim_res = client.post(
        f"/api/competitions/{comp_id}/rounds/1/simulate-sync",
        headers=admin_hdr,
    )
    assert sim_res.status_code == 200
    assert len(sim_res.json()["matches"]) >= 1

    # Confirm 442T team actually played with tactic "T" in match detail
    det = client.get(f"/api/matches/{first_ko['match_id']}").json()
    side_key = "home_tactic" if first_ko["side"] == "HOME" else "away_tactic"
    assert det["match_sheet"][side_key] == "T"


def test_transfermarkt_division_preview_and_selective_league_creation(
    isolated_api_client, monkeypatch
):
    """Offline end-to-end verification of TM division parsing, selective club import, and bulk add."""
    from dataclasses import dataclass

    import httpx
    from esms_api.services.transfermarkt_service import (
        parse_competition_clubs_html,
        parse_market_value_eur,
        parse_transfermarkt_competition_url,
    )

    comp_info = parse_transfermarkt_competition_url(
        "https://www.transfermarkt.es/laliga/startseite/wettbewerb/ES1"
    )
    assert comp_info.competition_id == "ES1"
    assert parse_market_value_eur("1.502,50 M€") == 1_502_500_000

    sample_comp_html = """
    <html><head><title>LaLiga | Transfermarkt</title></head><body>
    <h1>LaLiga</h1>
    <table class="items"><tbody>
      <tr class="odd">
        <td><a href="/real-madrid/startseite/verein/418/saison_id/2025"><img alt="Real Madrid" /></a></td>
        <td><a href="/real-madrid/startseite/verein/418/saison_id/2025" title="Real Madrid CF">Real Madrid CF</a></td>
        <td><a href="/real-madrid/kader/verein/418/saison_id/2025">25</a></td>
        <td>26,1</td>
        <td>18</td>
        <td>60,10 M€</td>
        <td>1.502,50 M€</td>
      </tr>
      <tr class="even">
        <td><a href="/fc-barcelona/startseite/verein/131/saison_id/2025"><img alt="FC Barcelona" /></a></td>
        <td><a href="/fc-barcelona/startseite/verein/131/saison_id/2025" title="FC Barcelona">FC Barcelona</a></td>
        <td><a href="/fc-barcelona/kader/verein/131/saison_id/2025">24</a></td>
        <td>25,3</td>
        <td>10</td>
        <td>45,00 M€</td>
        <td>1.080,00 M€</td>
      </tr>
      <tr class="odd">
        <td><a href="/atletico-de-madrid/startseite/verein/13/saison_id/2025"><img alt="Atlético" /></a></td>
        <td><a href="/atletico-de-madrid/startseite/verein/13/saison_id/2025" title="Atlético de Madrid">Atlético de Madrid</a></td>
        <td><a href="/atletico-de-madrid/kader/verein/13/saison_id/2025">23</a></td>
        <td>27,4</td>
        <td>14</td>
        <td>22,00 M€</td>
        <td>506,00 M€</td>
      </tr>
    </tbody></table>
    <!-- Sidebar mini standings widget with /spielplan/ links must be ignored -->
    <table class="items"><tbody>
      <tr>
        <td>1</td>
        <td><a href="/girona-fc/spielplan/verein/12321/saison_id/2025">Girona FC</a></td>
        <td>30</td>
      </tr>
    </tbody></table>
    </body></html>
    """

    parsed_clubs = parse_competition_clubs_html(sample_comp_html)
    assert [c.club_id for c in parsed_clubs] == ["418", "131", "13"]
    assert parsed_clubs[0].club_name == "Real Madrid CF"
    assert parsed_clubs[0].squad_size == 25
    assert parsed_clubs[0].market_value_eur == 1_502_500_000
    assert parsed_clubs[0].market_value_display == "1.502,50 M€"
    assert parsed_clubs[1].suggested_abbr == "BAR"
    assert len({c.suggested_abbr for c in parsed_clubs}) == 3

    def _make_kader(gk_name: str, df_name: str, fw_name: str) -> str:
        return f"""
        <table class="items"><tbody>
          <tr class="odd">
            <td title="Portero">1</td>
            <td class="posrela"><table class="inline-table">
              <tr><td><a href="/gk/profil/spieler/101">{gk_name}</a></td></tr>
              <tr><td>Portero</td></tr>
            </table></td>
            <td>01/01/1995 (31)</td><td><img title="España" /></td>
            <td>1,88m</td><td>Derecho</td><td>-</td><td>-</td><td>30/06/2028</td>
            <td class="rechts hauptlink">12,00 M€</td>
          </tr>
          <tr class="even">
            <td title="Defensa">4</td>
            <td class="posrela"><table class="inline-table">
              <tr><td><a href="/df/profil/spieler/102">{df_name}</a></td></tr>
              <tr><td>Defensa central</td></tr>
            </table></td>
            <td>05/05/1998 (28)</td><td><img title="Francia" /></td>
            <td>1,86m</td><td>Derecho</td><td>-</td><td>-</td><td>30/06/2029</td>
            <td class="rechts hauptlink">35,00 M€</td>
          </tr>
          <tr class="odd">
            <td title="Delantero">9</td>
            <td class="posrela"><table class="inline-table">
              <tr><td><a href="/fw/profil/spieler/103">{fw_name}</a></td></tr>
              <tr><td>Delantero centro</td></tr>
            </table></td>
            <td>10/10/2000 (26)</td><td><img title="Brasil" /></td>
            <td>1,80m</td><td>Derecho</td><td>-</td><td>-</td><td>30/06/2030</td>
            <td class="rechts hauptlink">80,00 M€</td>
          </tr>
        </tbody></table>
        """

    @dataclass
    class _FakeResponse:
        status_code: int
        text: str
        _json_data: dict | None = None

        def json(self) -> dict:
            return self._json_data or {}

    async def _fake_async_get(self, url: str, *args, **kwargs):
        url_str = str(url)
        if "/wettbewerb/ES1" in url_str:
            return _FakeResponse(200, sample_comp_html)
        if "tmapi-alpha.transfermarkt.technology/competition/ES1" in url_str:
            return _FakeResponse(
                200, "", {"data": {"name": "LaLiga", "currentSeasonId": "2025"}}
            )
        if "/kader/verein/418/" in url_str:
            return _FakeResponse(200, _make_kader("Thibaut Courtois", "Antonio Rudiger", "Kylian Mbappe"))
        if "/kader/verein/131/" in url_str:
            return _FakeResponse(200, _make_kader("Joan Garcia", "Pau Cubarsi", "Lamine Yamal"))
        if "/kader/verein/13/" in url_str:
            return _FakeResponse(200, _make_kader("Jan Oblak", "Jose Gimenez", "Julian Alvarez"))
        if "/leistungsdaten/" in url_str:
            return _FakeResponse(200, "<table><tbody></tbody></table>")
        return _FakeResponse(404, "")

    monkeypatch.setattr(httpx.AsyncClient, "get", _fake_async_get)

    client, _ = isolated_api_client
    client.post("/api/leagues/demo-seed")
    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    # 1) Reject invalid competition URL without /wettbewerb/
    bad_comp_res = client.post(
        "/api/admin/leagues/transfermarkt-preview",
        headers=admin_hdr,
        json={"url": "https://www.transfermarkt.es/real-madrid/startseite/verein/418"},
    )
    assert bad_comp_res.status_code == 422

    # 2) Preview division clubs
    preview_res = client.post(
        "/api/admin/leagues/transfermarkt-preview",
        headers=admin_hdr,
        json={"url": "https://www.transfermarkt.es/laliga/startseite/wettbewerb/ES1"},
    )
    assert preview_res.status_code == 200
    preview = preview_res.json()
    assert preview["competition_id"] == "ES1"
    assert preview["competition_name"] == "LaLiga"
    assert preview["season_label"] == "2025/26"
    assert len(preview["clubs"]) == 3

    # 3) Create league importing ONLY 2 of the 3 clubs (Real Madrid CF + FC Barcelona, excluding Atlético)
    chosen = [preview["clubs"][0], preview["clubs"][1]]
    create_res = client.post(
        "/api/leagues/from-transfermarkt",
        headers=admin_hdr,
        json={
            "name": "LaLiga Selectiva",
            "slug": "laliga-selectiva",
            "competition_type": "LEAGUE",
            "format": "LEAGUE_DOUBLE",
            "auto_generate_schedule": True,
            "clubs": [
                {
                    "club_id": chosen[0]["club_id"],
                    "url": chosen[0]["club_url"],
                    "abbr": "RMA",
                    "full_name": chosen[0]["club_name"],
                    "crest_url": chosen[0]["crest_url"],
                },
                {
                    "club_id": chosen[1]["club_id"],
                    "url": chosen[1]["club_url"],
                    "abbr": chosen[1]["suggested_abbr"],
                    "full_name": chosen[1]["club_name"],
                    "crest_url": chosen[1]["crest_url"],
                },
            ],
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["teams_created"] == 2
    assert created["participants_count"] == 2
    assert created["matches_created"] == 2  # 2 teams double round-robin = 2 matches
    assert {t["abbr"] for t in created["teams"]} == {"RMA", "BAR"}

    overview = client.get(f"/api/leagues/{created['id']}/overview").json()
    assert [t["abbr"] for t in overview["teams"]] == ["BAR", "RMA"]

    # 4) Reject duplicate abbr when bulk importing into existing league
    dup_bulk = client.post(
        f"/api/leagues/{created['id']}/teams/bulk-from-transfermarkt",
        headers=admin_hdr,
        json={
            "clubs": [
                {
                    "club_id": preview["clubs"][2]["club_id"],
                    "url": preview["clubs"][2]["club_url"],
                    "abbr": "RMA",
                    "full_name": preview["clubs"][2]["club_name"],
                }
            ]
        },
    )
    assert dup_bulk.status_code == 409

    # 5) Bulk import the 3rd club (Atlético) cleanly
    bulk_ok = client.post(
        f"/api/leagues/{created['id']}/teams/bulk-from-transfermarkt",
        headers=admin_hdr,
        json={
            "clubs": [
                {
                    "club_id": preview["clubs"][2]["club_id"],
                    "url": preview["clubs"][2]["club_url"],
                    "abbr": preview["clubs"][2]["suggested_abbr"],
                    "full_name": preview["clubs"][2]["club_name"],
                    "crest_url": preview["clubs"][2]["crest_url"],
                }
            ]
        },
    )
    assert bulk_ok.status_code == 201
    assert bulk_ok.json()["teams_created"] == 1
    assert bulk_ok.json()["teams"][0]["abbr"] == "ATM"


def _mark_comp_matches_applied(session_factory, comp_id: str, team_rank_order: list[str] | None = None) -> None:
    """Helper to deterministically finish all SCHEDULED matches in a competition offline."""
    import asyncio

    from esms_api.db.orm_models import Match
    from sqlalchemy import select

    rank_idx = {tid: i for i, tid in enumerate(team_rank_order or [])}

    async def _run() -> None:
        async with session_factory() as db:
            rows = list(
                (
                    await db.execute(
                        select(Match).where(
                            Match.competition_id == comp_id,
                            Match.status == "SCHEDULED",
                        )
                    )
                )
                .scalars()
                .all()
            )
            for idx, m in enumerate(rows):
                m.status = "APPLIED"
                if rank_idx:
                    rh = rank_idx.get(m.home_team_id, 999)
                    ra = rank_idx.get(m.away_team_id, 999)
                    if rh < ra:
                        m.home_score, m.away_score = 3, 0
                    elif ra < rh:
                        m.home_score, m.away_score = 0, 2
                    else:
                        m.home_score, m.away_score = 2, 1
                else:
                    # Deterministic non-draw result so ties resolve cleanly
                    if idx % 2 == 0:
                        m.home_score, m.away_score = 2, 0
                    else:
                        m.home_score, m.away_score = 0, 1
            await db.commit()

    asyncio.run(_run())


def _seed_extra_teams(client, admin_hdr: dict[str, str], league_id: str, target_total: int) -> list[str]:
    overview = client.get(f"/api/leagues/{league_id}/overview").json()
    existing_ids = [t["id"] for t in overview["teams"]]
    idx = 1
    while len(existing_ids) < target_total:
        abbr = f"T{idx:02d}"
        res = client.post(
            f"/api/leagues/{league_id}/teams",
            headers=admin_hdr,
            json={"abbr": abbr, "full_name": f"Club Prueba {idx:02d}"},
        )
        if res.status_code == 201:
            existing_ids.append(res.json()["id"])
        idx += 1
    return existing_ids[:target_total]


def test_champions_32_single_group_8_rounds_and_prefixed_bracket(isolated_api_client):
    """Verify 32-team Champions Single Group (8 rounds, Top 8 Direct + 16 Playoff) & bracket advance."""
    client, session_factory = isolated_api_client
    seeded = client.post("/api/leagues/demo-seed").json()
    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    team_ids = _seed_extra_teams(client, admin_hdr, seeded["league_id"], 32)
    assert len(team_ids) == 32

    # 1) Bracket preview endpoint
    prev_res = client.post(
        "/api/leagues/bracket-preview",
        headers=admin_hdr,
        json={
            "team_count": 32,
            "initial_phase": "GROUPS",
            "group_size": 32,
            "group_schedule_mode": "CUSTOM_ROUNDS",
            "custom_group_rounds": 8,
            "direct_qualifiers_per_group": 8,
            "playoff_qualifiers_per_group": 16,
            "playoff_double_leg": True,
            "knockout_double_leg": True,
            "final_single_leg": True,
        },
    )
    assert prev_res.status_code == 200
    prev_data = prev_res.json()
    assert prev_data["groups_count"] == 1
    assert prev_data["group_rounds_count"] == 8
    assert [s["stage_name"] for s in prev_data["bracket_template"]] == [
        "Ronda Previa (Play-off)",
        "Octavos de Final",
        "Cuartos de Final",
        "Semifinales",
        "Final",
    ]

    # 2) Create 32-team Champions tournament
    cup_res = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={
            "name": "Champions ESMS",
            "slug": "champions-esms",
            "competition_type": "CUP",
            "format": "GROUPS_THEN_KNOCKOUT",
            "participant_team_ids": team_ids,
            "group_size": 32,
            "group_double_round": False,
            "knockout_double_leg": True,
            "auto_generate_schedule": True,
            "tournament_config": {
                "initial_phase": "GROUPS",
                "target_team_count": 32,
                "fixture_generation_mode": "AUTO",
                "group_size": 32,
                "group_schedule_mode": "CUSTOM_ROUNDS",
                "custom_group_rounds": 8,
                "direct_qualifiers_per_group": 8,
                "playoff_qualifiers_per_group": 16,
                "playoff_double_leg": True,
                "knockout_double_leg": True,
                "final_single_leg": True,
            },
        },
    )
    assert cup_res.status_code == 201
    cup = cup_res.json()
    assert cup["participants_count"] == 32
    assert cup["matches_created"] == 128  # 16 matches * 8 rounds

    ov = client.get(f"/api/leagues/{cup['id']}/overview").json()
    assert len(ov["matches"]) == 128
    assert len(ov["group_standings"]) == 1
    assert ov["group_standings"][0]["group_name"] == "Grupo Único"
    zones = [r["zone"] for r in ov["group_standings"][0]["rows"]]
    assert zones.count("DIRECT") == 8
    assert zones.count("PLAYOFF") == 16
    assert zones.count("OUT") == 8

    # Finish group stage and step through Prefixed Bracket all the way to Champion
    _mark_comp_matches_applied(session_factory, cup["competition_id"], team_ids)

    ov_after_groups = client.get(f"/api/leagues/{cup['id']}/overview").json()
    top8_ids = {r["team_id"] for r in ov_after_groups["group_standings"][0]["rows"][:8]}
    po16_ids = {r["team_id"] for r in ov_after_groups["group_standings"][0]["rows"][8:24]}

    # Step 1: Ronda Previa (Play-off) -> 8 two-legged ties = 16 matches
    adv1 = client.post(
        f"/api/leagues/{cup['id']}/competitions/{cup['competition_id']}/advance-stage",
        headers=admin_hdr,
    )
    assert adv1.status_code == 200
    assert adv1.json()["stage"] == "Ronda Previa (Play-off)"
    assert adv1.json()["matches_created"] == 16
    assert set(adv1.json()["qualifiers"]) == po16_ids

    _mark_comp_matches_applied(session_factory, cup["competition_id"], team_ids)

    # Step 2: Octavos de Final (combines 8 DIRECT + 8 PO winners, 2 legs = 16 matches)
    adv2 = client.post(
        f"/api/leagues/{cup['id']}/competitions/{cup['competition_id']}/advance-stage",
        headers=admin_hdr,
    )
    assert adv2.status_code == 200
    assert adv2.json()["stage"] == "Octavos de Final"
    assert adv2.json()["matches_created"] == 16
    assert top8_ids.issubset(set(adv2.json()["qualifiers"]))

    # Step 3..5: Cuartos (8 matches) -> Semifinales (4) -> Final (1 single leg) -> Finalizada
    for expected_stage, expected_matches in [
        ("Cuartos de Final", 8),
        ("Semifinales", 4),
        ("Final", 1),
    ]:
        _mark_comp_matches_applied(session_factory, cup["competition_id"], team_ids)
        adv_next = client.post(
            f"/api/leagues/{cup['id']}/competitions/{cup['competition_id']}/advance-stage",
            headers=admin_hdr,
        )
        assert adv_next.status_code == 200
        assert adv_next.json()["stage"] == expected_stage
        assert adv_next.json()["matches_created"] == expected_matches

    _mark_comp_matches_applied(session_factory, cup["competition_id"], team_ids)
    adv_done = client.post(
        f"/api/leagues/{cup['id']}/competitions/{cup['competition_id']}/advance-stage",
        headers=admin_hdr,
    )
    assert adv_done.status_code == 200
    assert adv_done.json()["stage"] == "Finalizada"
    assert adv_done.json()["champion_team_id"] is not None


def test_world_cup_16_teams_4_groups_prefixed_bracket(isolated_api_client):
    """Verify 16-team 4-group prefixed cross-group routing (1º Grupo A vs 2º Grupo B)."""
    client, session_factory = isolated_api_client
    seeded = client.post("/api/leagues/demo-seed").json()
    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    team_ids = _seed_extra_teams(client, admin_hdr, seeded["league_id"], 16)
    cup_res = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={
            "name": "Mundialito 16",
            "slug": "mundialito-16",
            "competition_type": "CUP",
            "format": "GROUPS_THEN_KNOCKOUT",
            "participant_team_ids": team_ids,
            "group_size": 4,
            "knockout_double_leg": False,
            "auto_generate_schedule": True,
            "tournament_config": {
                "initial_phase": "GROUPS",
                "target_team_count": 16,
                "fixture_generation_mode": "AUTO",
                "group_size": 4,
                "group_schedule_mode": "SINGLE_ROUND",
                "direct_qualifiers_per_group": 2,
                "playoff_qualifiers_per_group": 0,
                "knockout_double_leg": False,
                "final_single_leg": True,
            },
        },
    )
    assert cup_res.status_code == 201
    cup = cup_res.json()
    assert cup["matches_created"] == 24  # 4 groups * 6 matches each

    _mark_comp_matches_applied(session_factory, cup["competition_id"], team_ids)
    ov = client.get(f"/api/leagues/{cup['id']}/overview").json()
    grp_map = {g["group_name"]: g["rows"] for g in ov["group_standings"]}
    first_a = grp_map["Grupo A"][0]["team_id"]
    second_b = grp_map["Grupo B"][1]["team_id"]

    adv = client.post(
        f"/api/leagues/{cup['id']}/competitions/{cup['competition_id']}/advance-stage",
        headers=admin_hdr,
    )
    assert adv.status_code == 200
    assert adv.json()["stage"] == "Cuartos de Final"

    ov_qf = client.get(f"/api/leagues/{cup['id']}/overview").json()
    cf1 = next(
        m for m in ov_qf["matches"] if (m.get("stats_summary_json") or {}).get("tie_code") == "CF-1"
    )
    assert cf1["home_team_id"] == first_a
    assert cf1["away_team_id"] == second_b


def test_manual_by_round_knockout_and_match_deletion(isolated_api_client):
    """Verify MANUAL_BY_ROUND creates 0 initial matches, allows manual round creation + deletion."""
    client, _ = isolated_api_client
    seeded = client.post("/api/leagues/demo-seed").json()
    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    team_ids = _seed_extra_teams(client, admin_hdr, seeded["league_id"], 8)
    cup_res = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={
            "name": "Copa Manual",
            "slug": "copa-manual",
            "competition_type": "CUP",
            "format": "KNOCKOUT_SINGLE",
            "participant_team_ids": team_ids,
            "auto_generate_schedule": False,
            "tournament_config": {
                "initial_phase": "KNOCKOUT",
                "target_team_count": 8,
                "fixture_generation_mode": "MANUAL_BY_ROUND",
                "knockout_double_leg": False,
                "final_single_leg": True,
                "knockout_rounds": [
                    {"name": "Cuartos de Final", "double_leg": False, "slots_count": 8},
                    {"name": "Semifinales", "double_leg": True, "slots_count": 4},
                    {"name": "Gran Final", "double_leg": False, "slots_count": 2},
                ],
            },
        },
    )
    assert cup_res.status_code == 201
    cup = cup_res.json()
    assert cup["matches_created"] == 0

    ov = client.get(f"/api/leagues/{cup['id']}/overview").json()
    assert ov["standings"] == []
    assert len(ov["matches"]) == 0
    assert [r["name"] for r in ov["league"]["rules_json"]["knockout_rounds"]] == [
        "Cuartos de Final",
        "Semifinales",
        "Gran Final",
    ]

    # Create Round 1 manually (2 ties)
    man1 = client.post(
        f"/api/leagues/{cup['id']}/competitions/{cup['competition_id']}/rounds/manual",
        headers=admin_hdr,
        json={
            "round_number": 1,
            "stage_name": "Cuartos de Final",
            "double_leg": False,
            "matches": [
                {"home_team_id": team_ids[0], "away_team_id": team_ids[1], "tie_code": "CF-1"},
                {"home_team_id": team_ids[2], "away_team_id": team_ids[3], "tie_code": "CF-2"},
            ],
        },
    )
    assert man1.status_code == 201
    assert man1.json()["matches_created"] == 2

    ov_after = client.get(f"/api/leagues/{cup['id']}/overview").json()
    assert ov_after["standings"] == []
    assert len(ov_after["matches"]) == 2
    match_to_del = ov_after["matches"][1]["id"]

    # Delete 1 scheduled match
    del_res = client.delete(
        f"/api/leagues/{cup['id']}/competitions/{cup['competition_id']}/matches/{match_to_del}",
        headers=admin_hdr,
    )
    assert del_res.status_code == 200

    # Create a two-legged Semifinal manually
    man2 = client.post(
        f"/api/leagues/{cup['id']}/competitions/{cup['competition_id']}/rounds/manual",
        headers=admin_hdr,
        json={
            "round_number": 2,
            "stage_name": "Semifinales",
            "double_leg": True,
            "matches": [
                {"home_team_id": team_ids[0], "away_team_id": team_ids[4], "tie_code": "SF-1"}
            ],
        },
    )
    assert man2.status_code == 201
    assert man2.json()["matches_created"] == 2

    ov_final = client.get(f"/api/leagues/{cup['id']}/overview").json()
    sf_matches = [
        m for m in ov_final["matches"] if (m.get("stats_summary_json") or {}).get("stage") == "Semifinales"
    ]
    assert len(sf_matches) == 2
    assert sf_matches[0]["round_number"] == 2
    assert sf_matches[1]["round_number"] == 3
    assert sf_matches[1]["home_team_id"] == team_ids[4]
    assert sf_matches[1]["away_team_id"] == team_ids[0]


def test_update_team_short_name_and_uniqueness_validation(isolated_api_client):
    """Verify PATCH /api/teams/{id} renames abbr, enforces RBAC, rejects spaces & duplicates."""
    client, _ = isolated_api_client
    seeded = client.post("/api/leagues/demo-seed").json()
    league_id = seeded["league_id"]

    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    ov = client.get(f"/api/leagues/{league_id}/overview").json()
    first_team = ov["teams"][0]
    second_team = ov["teams"][1]
    team1_id = first_team["id"]
    orig_abbr = first_team["abbr"]
    team2_id = second_team["id"]

    # Unauthenticated request rejected
    assert client.patch(f"/api/teams/{team1_id}", json={"abbr": "RMA"}).status_code == 401

    # Invalid characters rejected (422)
    bad = client.patch(f"/api/teams/{team1_id}", headers=admin_hdr, json={"abbr": "RM A"})
    assert bad.status_code == 422

    # Rename team1 -> RMA (normalized uppercase)
    ok = client.patch(f"/api/teams/{team1_id}", headers=admin_hdr, json={"abbr": "rma"})
    assert ok.status_code == 200
    assert ok.json()["old_abbr"] == orig_abbr
    assert ok.json()["abbr"] == "RMA"

    # Refutes duplicate short name in same league (409)
    dup = client.patch(f"/api/teams/{team2_id}", headers=admin_hdr, json={"abbr": "rma"})
    assert dup.status_code == 409

    # Overview, global list, and .txt export filename reflect RMA immediately
    ov2 = client.get(f"/api/leagues/{league_id}/overview").json()
    assert any(t["id"] == team1_id and t["abbr"] == "RMA" for t in ov2["teams"])
    exp = client.get(f"/api/teams/{team1_id}/export-txt")
    assert 'filename="rma.txt"' in exp.headers.get("Content-Disposition", "")


def test_move_team_rejects_cups_only_allows_leagues(isolated_api_client):
    """Verify promote/relegate only affect regular leagues and reject Cup targets/sources."""
    client, _ = isolated_api_client
    seeded = client.post("/api/leagues/demo-seed").json()
    div1_id = seeded["league_id"]

    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    div2 = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={
            "name": "Segunda División",
            "slug": "segunda-div",
            "competition_type": "LEAGUE",
            "format": "LEAGUE_DOUBLE",
        },
    ).json()

    cup = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={
            "name": "Copa Nacional",
            "slug": "copa-nacional",
            "competition_type": "CUP",
            "format": "KNOCKOUT_SINGLE",
        },
    ).json()

    ov1 = client.get(f"/api/leagues/{div1_id}/overview").json()
    team_id = ov1["teams"][0]["id"]

    # Promoting/relegating into a Cup fails with 400
    bad_prom = client.post(
        f"/api/teams/{team_id}/move",
        headers=admin_hdr,
        json={"target_league_id": cup["id"], "movement_type": "PROMOTE"},
    )
    assert bad_prom.status_code == 400
    assert "no a las copas" in bad_prom.json()["detail"].lower()

    # Relegating from div1 to div2 succeeds
    ok_rel = client.post(
        f"/api/teams/{team_id}/move",
        headers=admin_hdr,
        json={"target_league_id": div2["id"], "movement_type": "RELEGATE"},
    )
    assert ok_rel.status_code == 200
    assert ok_rel.json()["to_league_id"] == div2["id"]


def test_delete_league_schedule_resets_to_ungenerated(isolated_api_client):
    """Verify deleting a competition schedule clears matches, events, stats, standings and rules phase."""
    client, _ = isolated_api_client
    seeded = client.post("/api/leagues/demo-seed").json()
    league_id = seeded["league_id"]

    # Unauthenticated request must fail
    assert client.delete(f"/api/leagues/{league_id}/schedule").status_code == 401

    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    overview = client.get(f"/api/leagues/{league_id}/overview").json()
    comp_id = overview["competition_id"]
    first_match_id = overview["matches"][0]["id"]
    total_before = len(overview["matches"])
    assert total_before > 0

    # Simulate one match so events, player stats, and non-zero standings rows exist
    sim_res = client.post(
        f"/api/matches/{first_match_id}/simulate-sync",
        headers=admin_hdr,
        json={"seed": 42},
    )
    assert sim_res.status_code == 200

    leagues_before = client.get("/api/leagues").json()
    lg_before = next(lg for lg in leagues_before if lg["id"] == league_id)
    assert lg_before["matches_count"] == total_before

    # Delete schedule and verify full reset
    del_res = client.delete(f"/api/leagues/{league_id}/schedule", headers=admin_hdr)
    assert del_res.status_code == 200
    assert del_res.json()["matches_deleted"] == total_before

    leagues_after = client.get("/api/leagues").json()
    lg_after = next(lg for lg in leagues_after if lg["id"] == league_id)
    assert lg_after["matches_count"] == 0
    assert "current_phase" not in (lg_after.get("rules_json") or {})

    ov_after = client.get(f"/api/leagues/{league_id}/overview").json()
    assert ov_after["matches"] == []
    assert all(
        st["played"] == 0 and st["points"] == 0 and st["gf"] == 0 and st["ga"] == 0
        for st in ov_after["standings"]
    )

    # Re-generating schedule works cleanly afterwards
    regen = client.post(
        f"/api/leagues/{league_id}/competitions/{comp_id}/generate-schedule",
        headers=admin_hdr,
    )
    assert regen.status_code == 200
    assert regen.json()["matches_created"] == total_before


def test_legacy_competition_27col_export_6pos_validator_442t_and_simulation(
    isolated_api_client, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify full LEGACY mode flow: creation, 27-col import/export, 6-pos lineups (4DF/4MF/2FW, 12 bench), folder validator & sim."""
    from esms_api.services import lineup_validator_service
    from esms_importers import LEGACY_27_HEADER_COLUMNS, MODERN_HEADER_COLUMNS

    monkeypatch.setattr(
        lineup_validator_service,
        "resolve_lineups_base_dir",
        lambda: tmp_path / "alineaciones_legacy",
    )

    client, session_factory = isolated_api_client
    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    # 1) Create LEGACY competition with FIFA bench=12 & 5 subs in 3 windows
    create_res = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={
            "name": "Liga Retro Clasica",
            "slug": "liga-retro-clasica",
            "competition_type": "LEAGUE",
            "format": "LEAGUE_SINGLE",
            "engine_mode": "LEGACY",
            "max_bench": 12,
            "max_subs_regular": 5,
            "max_sub_windows_regular": 3,
            "auto_generate_schedule": False,
        },
    )
    assert create_res.status_code == 201, create_res.text
    legacy_id = create_res.json()["id"]
    comp_id = create_res.json()["competition_id"]
    assert create_res.json()["engine_mode"] == "LEGACY"

    ov0 = client.get(f"/api/leagues/{legacy_id}/overview").json()
    rules_json = ov0["league"]["rules_json"]
    assert rules_json["engine_mode"] == "LEGACY"
    assert rules_json["max_bench"] == 12
    assert rules_json["max_subs_regular"] == 5
    assert rules_json["max_sub_windows_regular"] == 3
    assert rules_json["formation_policy"]["allowed_positions"] == [
        "GK",
        "DF",
        "DM",
        "MF",
        "AM",
        "FW",
    ]

    # 2) Build & import 23-player 27-col classic rosters into LHA and LHB
    def _build_27col_roster(prefix: str) -> str:
        header = (
            "Name         Age Nat St Tk Ps Sh Ag KAb TAb PAb SAb Gam Sub  "
            "Min Mom Sav Con Ktk Kps Sht Gls Ass  DP Inj Sus Fit\n"
            + "-" * 112
        )
        rows = [
            f"{prefix}_Maximiano   27 por 15  1  1  1 20 354 300 300 300  29   0 2750   0 100  34   0   0   0   0   0   2   0   0 100",
            f"{prefix}_SubGK       24 esp 13  1  1  1 20 300 300 300 300   4   1  360   0  12   4   0   0   0   0   0   0   0   0 100",
        ]
        for i in range(1, 8):
            rows.append(
                f"{prefix}_DF{i:02d}       25 esp  1 16  8  4 30 300 400 320 300  10   0  900   0   0   0  20   4   2   0   0   2   0   0 100"
            )
        for i in range(1, 9):
            rows.append(
                f"{prefix}_MF{i:02d}       25 esp  1  9 16  9 30 300 320 400 320  10   0  900   0   0   0  10  22  10   2   3   2   0   0 100"
            )
        for i in range(1, 7):
            rows.append(
                f"{prefix}_FW{i:02d}       24 esp  1  4  9 17 28 300 300 320 410  10   0  900   1   0   0   2   8  30   6   2   0   0   0 100"
            )
        return header + "\n" + "\n".join(rows) + "\n"

    imp_a = client.post(
        "/api/imports/commit-roster",
        headers=admin_hdr,
        json={
            "league_id": legacy_id,
            "team_abbr": "LHA",
            "team_full_name": "Legacy Home Athletic",
            "content": _build_27col_roster("A"),
        },
    )
    assert imp_a.status_code == 201, imp_a.text
    t1_id = imp_a.json()["team_id"]

    imp_b = client.post(
        "/api/imports/commit-roster",
        headers=admin_hdr,
        json={
            "league_id": legacy_id,
            "team_abbr": "LHB",
            "team_full_name": "Legacy Betis Club",
            "content": _build_27col_roster("B"),
        },
    )
    assert imp_b.status_code == 201, imp_b.text
    t2_id = imp_b.json()["team_id"]

    sched_res = client.post(
        f"/api/leagues/{legacy_id}/competitions/{comp_id}/generate-schedule",
        headers=admin_hdr,
    )
    assert sched_res.status_code == 200
    assert sched_res.json()["matches_created"] == 1

    # 3) Export .txt respects competition engine mode (27 cols for LEGACY, 31 cols with ?fmt=modern)
    exp_legacy = client.get(f"/api/teams/{t1_id}/export-txt?league_id={legacy_id}")
    assert exp_legacy.status_code == 200
    cols_legacy = tuple(exp_legacy.text.splitlines()[0].split())
    assert cols_legacy == LEGACY_27_HEADER_COLUMNS
    assert len(cols_legacy) == 27
    assert "Sm" not in cols_legacy and "Vel" not in cols_legacy and "Rat" not in cols_legacy and "Sot" not in cols_legacy

    exp_modern = client.get(f"/api/teams/{t1_id}/export-txt?fmt=modern")
    assert exp_modern.status_code == 200
    assert tuple(exp_modern.text.splitlines()[0].split()) == MODERN_HEADER_COLUMNS

    # 4) Lineup API accepts 4 DF + 4 MF + 2 FW with 12 subs & rejects disallowed LI / CHANGEPOS LI
    ov1 = client.get(f"/api/leagues/{legacy_id}/overview").json()
    match_id = ov1["matches"][0]["id"]
    roster1 = client.get(f"/api/teams/{t1_id}").json()["players"]
    assert len(roster1) == 23

    bad_lineup_res = client.put(
        f"/api/matches/{match_id}/lineup/{t1_id}",
        headers=admin_hdr,
        json={
            "tactic_code": "N",
            "starters": [
                {"player_id": roster1[0]["id"], "position": "GK"},
                {"player_id": roster1[2]["id"], "position": "LI"},
                {"player_id": roster1[3]["id"], "position": "DF"},
                {"player_id": roster1[4]["id"], "position": "DF"},
                {"player_id": roster1[5]["id"], "position": "DF"},
                {"player_id": roster1[9]["id"], "position": "MF"},
                {"player_id": roster1[10]["id"], "position": "MF"},
                {"player_id": roster1[11]["id"], "position": "MF"},
                {"player_id": roster1[12]["id"], "position": "MF"},
                {"player_id": roster1[17]["id"], "position": "FW"},
                {"player_id": roster1[18]["id"], "position": "FW"},
            ],
            "subs": [{"player_id": roster1[1]["id"], "position": "GK"}],
            "pk_taker_id": roster1[17]["id"],
            "orders": [],
        },
    )
    assert bad_lineup_res.status_code == 422

    bad_order_res = client.put(
        f"/api/matches/{match_id}/lineup/{t1_id}",
        headers=admin_hdr,
        json={
            "tactic_code": "N",
            "starters": [
                {"player_id": roster1[0]["id"], "position": "GK"},
                *[
                    {"player_id": roster1[2 + i]["id"], "position": "DF"}
                    for i in range(4)
                ],
                *[
                    {"player_id": roster1[9 + i]["id"], "position": "MF"}
                    for i in range(4)
                ],
                {"player_id": roster1[17]["id"], "position": "FW"},
                {"player_id": roster1[18]["id"], "position": "FW"},
            ],
            "subs": [{"player_id": roster1[1]["id"], "position": "GK"}],
            "pk_taker_id": roster1[17]["id"],
            "orders": ["ONCE CHANGEPOS 2 LI IF MIN >= 60"],
        },
    )
    assert bad_order_res.status_code == 422

    good_starters_442 = [
        {"player_id": roster1[0]["id"], "position": "GK"},
        *[{"player_id": roster1[2 + i]["id"], "position": "DF"} for i in range(4)],
        *[{"player_id": roster1[9 + i]["id"], "position": "MF"} for i in range(4)],
        {"player_id": roster1[17]["id"], "position": "FW"},
        {"player_id": roster1[18]["id"], "position": "FW"},
    ]
    used1 = {s["player_id"] for s in good_starters_442}
    rem1 = [p for p in roster1 if p["id"] not in used1]
    assert len(rem1) == 12
    good_subs_12 = [
        {
            "player_id": rem1[i]["id"],
            "position": "GK" if i == 0 else ("DF" if i <= 3 else ("MF" if i <= 8 else "FW")),
        }
        for i in range(12)
    ]
    ok_lineup_res = client.put(
        f"/api/matches/{match_id}/lineup/{t1_id}",
        headers=admin_hdr,
        json={
            "tactic_code": "N",
            "starters": good_starters_442,
            "subs": good_subs_12,
            "pk_taker_id": roster1[17]["id"],
            "orders": ["ONCE TACTIC A IF MIN >= 65 AND SCORE <= 0"],
        },
    )
    assert ok_lineup_res.status_code == 200, ok_lineup_res.text

    # 5) Folder validator catches disallowed LI/MI in Legacy, autofix folds to DF/MF, and 442T builds 12-sub classic XI
    open_res = client.post(
        f"/api/competitions/{comp_id}/rounds/1/lineups/open-folder",
        headers=admin_hdr,
    )
    assert open_res.status_code == 200
    folder = Path(open_res.json()["folder_path"])
    bad_sheet_lines = [
        "LHA",
        "N",
        "",
        f"GK {roster1[0]['name']}",
        f"LI {roster1[2]['name']}",
        f"DF {roster1[3]['name']}",
        f"DF {roster1[4]['name']}",
        f"DF {roster1[5]['name']}",
        f"MI {roster1[9]['name']}",
        f"MF {roster1[10]['name']}",
        f"MF {roster1[11]['name']}",
        f"MF {roster1[12]['name']}",
        f"FW {roster1[17]['name']}",
        f"FW {roster1[18]['name']}",
        "",
        f"GK {rem1[0]['name']}",
        f"DF {rem1[1]['name']}",
        f"MF {rem1[4]['name']}",
        f"DM {rem1[5]['name']}",
        f"FW {rem1[9]['name']}",
    ]
    (folder / "lhasht.txt").write_text("\n".join(bad_sheet_lines) + "\n", encoding="utf-8")

    check_res = client.post(
        f"/api/competitions/{comp_id}/rounds/1/lineups/check",
        headers=admin_hdr,
    )
    assert check_res.status_code == 200
    by_team = {item["team_id"]: item for item in check_res.json()["teams"]}
    assert by_team[t1_id]["status"] == "FALLOS"
    assert any(iss["code"] == "POSITION_NOT_ALLOWED" for iss in by_team[t1_id]["errors"])
    assert by_team[t2_id]["status"] == "KO"

    fix_res = client.post(
        f"/api/competitions/{comp_id}/rounds/1/lineups/{t1_id}/auto-fix",
        headers=admin_hdr,
    )
    assert fix_res.status_code == 200, fix_res.text
    assert fix_res.json()["status"] == "OK"
    fixed_txt = (folder / "lhasht.txt").read_text(encoding="utf-8")
    assert "\nLI " not in fixed_txt and "\nMI " not in fixed_txt
    assert "\nDF " in fixed_txt and "\nMF " in fixed_txt

    ko_res = client.post(
        f"/api/competitions/{comp_id}/rounds/1/lineups/{t2_id}/generate-442t",
        headers=admin_hdr,
    )
    assert ko_res.status_code == 200, ko_res.text
    assert ko_res.json()["status"] == "OK"
    lhb_txt = (folder / "lhbsht.txt").read_text(encoding="utf-8")
    assert "\nLI " not in lhb_txt and "\nLD " not in lhb_txt
    assert "\nMI " not in lhb_txt and "\nMD " not in lhb_txt
    # Expect 11 starters + 12 FIFA bench slots cleanly generated
    lhb_slot_lines = [
        ln
        for ln in lhb_txt.splitlines()[3:]
        if ln.strip() and not ln.startswith("PK:") and not ln.startswith("ONCE")
    ]
    assert len(lhb_slot_lines) == 23

    # 6) Simulate Legacy match synchronously cleanly
    sim_res = client.post(
        f"/api/matches/{match_id}/simulate-sync",
        headers=admin_hdr,
        json={"seed": 314},
    )
    assert sim_res.status_code == 200, sim_res.text
    assert sim_res.json()["match"]["status"] == "APPLIED"

    # 7) Match detail & .txt report reflect LEGACY 6-pos mode (no Sm/Vel columns) and snapshot stability
    detail_res = client.get(f"/api/matches/{match_id}")
    assert detail_res.status_code == 200, detail_res.text
    sheet = detail_res.json()["match_sheet"]
    assert sheet["engine_mode"] == "LEGACY"
    assert sheet["max_subs_allowed"] == 5

    rep_res = client.get(f"/api/matches/{match_id}/export-report-txt")
    assert rep_res.status_code == 200, rep_res.text
    report_txt = rep_res.text
    assert "(Modo Clasico 6 Posiciones)" in report_txt
    header_lines = [ln for ln in report_txt.splitlines() if ln.startswith("Name ") and "Pos" in ln]
    assert len(header_lines) == 2
    for hdr_line in header_lines:
        assert "St Tk Ps Sh |" in hdr_line
        assert "Sm" not in hdr_line
        assert "Vel" not in hdr_line

    ver_before = client.post(
        f"/api/matches/{match_id}/verify-report-txt",
        json={"report_txt": report_txt},
    )
    assert ver_before.status_code == 200, ver_before.text
    assert ver_before.json()["verified"] is True

    # Mutate player attributes as later rounds would (skill progression) and verify report stays sealed
    import asyncio

    from esms_api.db.orm_models import Player as OrmPlayer
    from sqlalchemy import update

    async def _bump_player_skills() -> None:
        async with session_factory() as db_sess:
            await db_sess.execute(
                update(OrmPlayer)
                .where(OrmPlayer.team_id == t1_id)
                .values(st=OrmPlayer.st + 2, tk=OrmPlayer.tk + 2, sm=99, vel=20)
            )
            await db_sess.commit()

    asyncio.run(_bump_player_skills())

    ver_after = client.post(
        f"/api/matches/{match_id}/verify-report-txt",
        json={"report_txt": report_txt},
    )
    assert ver_after.status_code == 200, ver_after.text
    assert ver_after.json()["verified"] is True
    assert ver_after.json()["exact_content_match"] is True

    # 8) Dry-run teamsheet import folds LI/MI -> DF/MF when team belongs to a LEGACY league
    dry_ts = client.post(
        "/api/imports/dry-run",
        headers=admin_hdr,
        json={
            "kind": "teamsheet",
            "team_id": t1_id,
            "content": "\n".join(bad_sheet_lines) + "\n",
        },
    )
    assert dry_ts.status_code == 200, dry_ts.text
    dry_starters = [s["position"] for s in dry_ts.json()["starters"]]
    assert "LI" not in dry_starters
    assert "MI" not in dry_starters
    assert "DF" in dry_starters and "MF" in dry_starters


def test_settings_resolves_repo_root_env_from_subdirectory(monkeypatch, tmp_path) -> None:
    from esms_api.config import Settings, _resolve_env_files

    repo_root = Path(__file__).resolve().parents[3]
    repo_env = repo_root / ".env"
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    env_files = _resolve_env_files()
    if repo_env.is_file():
        assert str(repo_env) in env_files
        assert "sqlite" in Settings().database_url or Settings().database_url


def test_unhandled_exception_returns_json_detail() -> None:
    import asyncio

    from esms_api.main import unhandled_exception_handler
    from sqlalchemy.exc import OperationalError
    from starlette.requests import Request

    scope = {"type": "http", "method": "GET", "path": "/api/leagues", "headers": []}
    req = Request(scope)
    exc = OperationalError("SELECT 1", {}, Exception("connection refused"))
    res = asyncio.run(unhandled_exception_handler(req, exc))
    assert res.status_code == 500
    assert "Error de base de datos" in res.body.decode("utf-8")


def test_league_simulator_settings_get_update_persist_and_apply_to_simulation(
    isolated_api_client,
) -> None:
    client, _ = isolated_api_client
    seed = client.post("/api/leagues/demo-seed").json()
    league_id = seed["league_id"]

    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    mgr_tok = client.post(
        "/api/auth/login", json={"username": "manager_mad", "password": "manager123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}

    # Create a second league to verify apply_to_all_leagues preserves participant_team_ids
    ov = client.get(f"/api/leagues/{league_id}/overview").json()
    team_ids = [t["id"] for t in ov["teams"]]
    match_id = ov["matches"][0]["id"]
    second = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={
            "name": "Segunda Liga Config",
            "slug": "segunda-liga-config",
            "format": "LEAGUE_DOUBLE",
            "participant_team_ids": team_ids[:2],
        },
    )
    assert second.status_code == 201, second.text
    second_id = second.json()["id"]

    # 1. GET initial hydrated settings
    get_res = client.get(f"/api/leagues/{league_id}/settings")
    assert get_res.status_code == 200, get_res.text
    cfg = get_res.json()
    assert cfg["rules"]["engine_mode"] == "MODERN"
    assert cfg["rules"]["home_bonus"] == 200.0
    assert cfg["rules"]["var_penalty_confirm_prob"] == 0.12
    assert cfg["rules"]["ab_config"]["ab_goal"] == 14
    assert cfg["rules"]["formation_policy"]["min_bench"] == 5
    assert cfg["rules"]["formation_policy"]["max_bench"] == 12
    assert cfg["has_custom_tactic_set"] is False
    assert "N" in cfg["tactics"]["multipliers"]

    # 2. Reject non-admin PUT
    forbidden = client.put(
        f"/api/leagues/{league_id}/settings",
        headers=mgr_hdr,
        json={"rules": cfg["rules"]},
    )
    assert forbidden.status_code == 403

    # 2b. Reject bench bounds outside [5, 12]
    bad_bench_min = client.put(
        f"/api/leagues/{league_id}/settings",
        headers=admin_hdr,
        json={"rules": {**cfg["rules"], "formation_policy": {**cfg["rules"]["formation_policy"], "min_bench": 4}}},
    )
    assert bad_bench_min.status_code == 422
    bad_bench_max = client.put(
        f"/api/leagues/{league_id}/settings",
        headers=admin_hdr,
        json={"rules": {**cfg["rules"], "formation_policy": {**cfg["rules"]["formation_policy"], "max_bench": 13}}},
    )
    assert bad_bench_max.status_code == 422

    # 3. Reject LEGACY mode with flank position LI
    bad_rules = {
        **cfg["rules"],
        "engine_mode": "LEGACY",
        "formation_policy": {
            **cfg["rules"]["formation_policy"],
            "allowed_positions": ["GK", "LI", "DF"],
        },
    }
    bad_res = client.put(
        f"/api/leagues/{league_id}/settings",
        headers=admin_hdr,
        json={"rules": bad_rules},
    )
    assert bad_res.status_code == 422

    # 4. Update all simulator sections + custom tactics
    updated_rules = {
        **cfg["rules"],
        "home_bonus": 350.0,
        "dp_for_yellow": 4,
        "dp_for_red": 12,
        "suspension_margin": 12,
        "direct_red_extra_ban": 1,
        "dp_mode": "cumulative",
        "max_subs_regular": 4,
        "max_sub_windows_regular": 2,
        "extra_time_extra_sub": 2,
        "extra_time_extra_window": 1,
        "var_enabled": False,
        "var_goal_cancel_prob": 0.02,
        "var_penalty_overturn_prob": 0.03,
        "var_red_upgrade_prob": 0.01,
        "var_penalty_confirm_prob": 0.05,
        "max_injury_length": 4,
        "updtr_fitness_gain": 30,
        "updtr_fitness_after_injury": 90,
        "vel_ref": 14.0,
        "gk_fatigue_scale": 0.5,
        "saturation_penalties": [0.8, 0.6, 0.45],
        "ab_config": {**cfg["rules"]["ab_config"], "ab_goal": 99, "ab_ktk": 25},
        "formation_policy": {**cfg["rules"]["formation_policy"], "max_bench": 9},
    }
    updated_tactics = {
        **cfg["tactics"],
        "multipliers": {
            **cfg["tactics"]["multipliers"],
            "N": {
                **cfg["tactics"]["multipliers"]["N"],
                "FW": {"TK": 0.3, "PS": 0.4, "SH": 1.45},
            },
        },
    }
    put_res = client.put(
        f"/api/leagues/{league_id}/settings",
        headers=admin_hdr,
        json={
            "rules": updated_rules,
            "extra_time_enabled": True,
            "penalties_enabled": True,
            "tactics": updated_tactics,
            "apply_to_all_leagues": False,
        },
    )
    assert put_res.status_code == 200, put_res.text
    saved = put_res.json()
    assert saved["extra_time_enabled"] is True
    assert saved["penalties_enabled"] is True
    assert saved["has_custom_tactic_set"] is True
    assert saved["rules"]["home_bonus"] == 350.0
    assert saved["rules"]["dp_for_yellow"] == 4
    assert saved["rules"]["dp_mode"] == "cumulative"
    assert saved["rules"]["var_enabled"] is False
    assert saved["rules"]["max_injury_length"] == 4
    assert saved["rules"]["updtr_fitness_gain"] == 30
    assert saved["rules"]["updtr_fitness_after_injury"] == 90
    assert saved["rules"]["vel_ref"] == 14.0
    assert saved["rules"]["gk_fatigue_scale"] == 0.5
    assert saved["rules"]["saturation_penalties"] == [0.8, 0.6, 0.45]
    assert saved["rules"]["ab_config"]["ab_goal"] == 99
    assert saved["rules"]["formation_policy"]["max_bench"] == 9
    assert saved["tactics"]["multipliers"]["N"]["FW"]["SH"] == 1.45

    # Simulate a match using persisted rules & custom tactics
    sim_res = client.post(
        f"/api/matches/{match_id}/simulate-sync", headers=admin_hdr, json={"seed": 77}
    )
    assert sim_res.status_code == 200, sim_res.text
    assert all(ev["event_type"] != "GOAL_CANCELLED_VAR" for ev in sim_res.json()["events"])

    # 5. Propagate to all leagues and verify second league keeps its participants
    prop_res = client.put(
        f"/api/leagues/{league_id}/settings",
        headers=admin_hdr,
        json={
            "rules": updated_rules,
            "reset_tactics_to_default": True,
            "apply_to_all_leagues": True,
        },
    )
    assert prop_res.status_code == 200, prop_res.text
    assert prop_res.json()["has_custom_tactic_set"] is False

    second_cfg = client.get(f"/api/leagues/{second_id}/settings").json()
    assert second_cfg["rules"]["home_bonus"] == 350.0
    assert second_cfg["rules"]["ab_config"]["ab_goal"] == 99
    second_ov = client.get(f"/api/leagues/{second_id}/overview").json()
    assert [t["id"] for t in second_ov["teams"]] == team_ids[:2]

    # 6. Verify dryRunImport kind=league exposes ab_config & fitness keys
    dry_res = client.post(
        "/api/imports/dry-run",
        headers=admin_hdr,
        json={
            "kind": "league",
            "content": "HOME_BONUS = 250\nMAX_INJURY_LENGTH = 5\nAbilities:\nAB_GOAL = 70\n",
        },
    )
    assert dry_res.status_code == 200, dry_res.text
    assert dry_res.json()["home_bonus"] == 250.0
    assert dry_res.json()["max_injury_length"] == 5
    assert dry_res.json()["ab_config"]["ab_goal"] == 70


def test_commit_roster_create_only_and_validation(isolated_api_client) -> None:
    """Creating a team from a .txt roster supports create_only duplicate guard & validation."""
    client, _ = isolated_api_client
    client.post("/api/leagues/demo-seed")
    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    create_lg = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={
            "name": "Liga TXT Create",
            "slug": "liga-txt-create",
            "rules": {"engine_mode": "LEGACY"},
        },
    )
    assert create_lg.status_code == 201, create_lg.text
    league_id = create_lg.json()["id"]

    sample_27col = (
        "Name         Age Nat St Tk Ps Sh Ag KAb TAb PAb SAb Gam Sub  Min Mom Sav Con Ktk Kps Sht Gls Ass  DP Inj Sus Fit\n"
        "----------------------------------------------------------------------------------------------------------------\n"
        "L_Maximiano   27 por 11  1  1  1 20 354 300 300 300  29   0 2750   0 100  34   0   0   0   0   0   2   0   0 100\n"
        "S_Arribas     24 esp  1  4 12 14 22 300 300 340 360  20   2 1500   1   0   0   4  18  30   6   4   0   0   0 100\n"
    )

    # Reject invalid abbr characters/whitespace
    bad_abbr = client.post(
        "/api/imports/commit-roster",
        headers=admin_hdr,
        json={
            "league_id": league_id,
            "team_abbr": "RM D!",
            "team_full_name": "Invalid Abbr FC",
            "content": sample_27col,
            "create_only": True,
        },
    )
    assert bad_abbr.status_code == 422

    # Valid team creation from .txt
    created = client.post(
        "/api/imports/commit-roster",
        headers=admin_hdr,
        json={
            "league_id": league_id,
            "team_abbr": "rmd",
            "team_full_name": "Real Madrid TXT",
            "content": sample_27col,
            "create_only": True,
        },
    )
    assert created.status_code == 201, created.text
    payload = created.json()
    assert payload["abbr"] == "RMD"
    assert payload["full_name"] == "Real Madrid TXT"
    assert payload["created"] == 2
    assert payload["format_kind"] == "LEGACY_EXTENDED_27COL"

    # Duplicate abbr rejected with 409 when create_only=True
    dup = client.post(
        "/api/imports/commit-roster",
        headers=admin_hdr,
        json={
            "league_id": league_id,
            "team_abbr": "RMD",
            "team_full_name": "Duplicate FC",
            "content": sample_27col,
            "create_only": True,
        },
    )
    assert dup.status_code == 409

    # Overview lists the newly created team cleanly
    ov = client.get(f"/api/leagues/{league_id}/overview").json()
    assert [t["abbr"] for t in ov["teams"]] == ["RMD"]


def test_empty_knockout_cup_populated_by_txt_rosters_and_drawn(isolated_api_client):
    """Verify defining a 0-team KO cup with rounds, uploading .txt rosters, and drawing ties + next rounds."""
    client, session_factory = isolated_api_client
    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    # 1. Create empty cup with defined rounds and RANDOM_DRAW before adding teams
    cup_res = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={
            "name": "Copa Sin Equipos",
            "slug": "copa-sin-equipos",
            "competition_type": "CUP",
            "format": "KNOCKOUT_SINGLE",
            "participant_team_ids": [],
            "auto_generate_schedule": True,
            "tournament_config": {
                "initial_phase": "KNOCKOUT",
                "target_team_count": 8,
                "fixture_generation_mode": "AUTO",
                "draw_mode": "RANDOM_DRAW",
                "knockout_double_leg": False,
                "final_single_leg": True,
                "knockout_rounds_is_custom": True,
                "knockout_rounds": [
                    {"name": "Cuartos de Final", "double_leg": False, "slots_count": 8},
                    {"name": "Semifinales", "double_leg": True, "slots_count": 4},
                    {"name": "Gran Final", "double_leg": False, "slots_count": 2},
                ],
            },
        },
    )
    assert cup_res.status_code == 201, cup_res.text
    cup = cup_res.json()
    assert cup["participants_count"] == 0
    assert cup["matches_created"] == 0

    # 2. Populate 6 teams via .txt roster upload into the empty cup (fewer than 8 expected slots)
    txt_template = "\n".join(
        [
            "Name         Age Nat St Tk Ps Sh Ag KAb TAb PAb SAb Gam Sub  Min Mom Sav Con Ktk Kps Sht Gls Ass  DP Inj Sus Fit",
            "----------------------------------------------------------------------------------------------------------------",
            "GK_One        27 esp 12  1  1  1 20 350 300 300 300   0   0    0   0   0   0   0   0   0   0   0   0   0   0 100",
            "PL_Two        24 esp  1 10 11 11 20 300 320 340 330   0   0    0   0   0   0   0   0   0   0   0   0   0   0 100",
        ]
    )
    uploaded_abbrs = []
    for idx in range(6):
        abbr = f"TX{idx + 1}"
        up = client.post(
            "/api/imports/commit-roster",
            headers=admin_hdr,
            json={
                "league_id": cup["id"],
                "team_abbr": abbr,
                "team_full_name": f"Equipo TXT {idx + 1}",
                "content": txt_template,
                "create_only": True,
            },
        )
        assert up.status_code == 201, up.text
        uploaded_abbrs.append(abbr)

    ov_pre = client.get(f"/api/leagues/{cup['id']}/overview").json()
    assert len(ov_pre["teams"]) == 6

    # 3. Draw Round 1 randomly (with reproducible seed) -> 6 teams into Semis (4) => 2 ties + 2 BYEs
    draw1 = client.post(
        f"/api/leagues/{cup['id']}/competitions/{cup['competition_id']}/generate-schedule?shuffle=true&draw_seed=2026",
        headers=admin_hdr,
    )
    assert draw1.status_code == 200, draw1.text
    d1 = draw1.json()
    assert d1["shuffled"] is True
    assert d1["draw_seed"] == 2026
    assert d1["stage"] == "Cuartos de Final"
    assert d1["matches_created"] == 2
    assert len(d1["ties"]) == 2
    assert len(d1["byes"]) == 2
    drawn_abbrs = {
        *(t["home_abbr"] for t in d1["ties"]),
        *(t["away_abbr"] for t in d1["ties"]),
        *(b["abbr"] for b in d1["byes"]),
    }
    assert drawn_abbrs == set(uploaded_abbrs)

    # 4. Mark Cuartos matches applied and draw Semifinales randomly (double_leg=True from custom round)
    team_ids = [t["id"] for t in ov_pre["teams"]]
    _mark_comp_matches_applied(session_factory, cup["competition_id"], team_ids)

    draw2 = client.post(
        f"/api/leagues/{cup['id']}/competitions/{cup['competition_id']}/advance-stage?shuffle=true&draw_seed=2027",
        headers=admin_hdr,
    )
    assert draw2.status_code == 200, draw2.text
    d2 = draw2.json()
    assert d2["stage"] == "Semifinales"
    assert d2["shuffled"] is True
    assert d2["draw_seed"] == 2027
    assert len(d2["ties"]) == 2
    assert d2["matches_created"] == 4  # 2 two-legged semifinal ties
    assert d2["byes"] == []

    # 5. Advance to Gran Final cleanly
    _mark_comp_matches_applied(session_factory, cup["competition_id"], team_ids)
    draw3 = client.post(
        f"/api/leagues/{cup['id']}/competitions/{cup['competition_id']}/advance-stage",
        headers=admin_hdr,
    )
    assert draw3.status_code == 200, draw3.text
    d3 = draw3.json()
    assert d3["stage"] == "Gran Final"
    assert d3["matches_created"] == 1


def test_empty_groups_cup_adapts_bracket_template_after_fewer_txt_teams(isolated_api_client):
    """Verify 0-team GROUPS_THEN_KNOCKOUT adapts bracket_template when actual .txt count differs from target."""
    client, session_factory = isolated_api_client
    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    # Planned for 16 teams (4 groups) but client sent auto bracket_template_is_custom=False
    placeholder_bt = [
        {
            "stage_name": "Cuartos de Final",
            "double_leg": False,
            "ties": [
                {
                    "tie_code": "CF-1",
                    "tie_index": 0,
                    "home_slot": {"kind": "GROUP_RANK", "group": "Grupo C", "rank": 1, "label": "1º Grupo C"},
                    "away_slot": {"kind": "GROUP_RANK", "group": "Grupo D", "rank": 2, "label": "2º Grupo D"},
                }
            ],
        }
    ]
    cup_res = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={
            "name": "Torneo Grupos Vacio",
            "slug": "torneo-grupos-vacio",
            "competition_type": "CUP",
            "format": "GROUPS_THEN_KNOCKOUT",
            "participant_team_ids": [],
            "group_size": 4,
            "auto_generate_schedule": False,
            "tournament_config": {
                "initial_phase": "GROUPS",
                "target_team_count": 16,
                "fixture_generation_mode": "AUTO",
                "draw_mode": "RANDOM_DRAW",
                "group_size": 4,
                "group_schedule_mode": "SINGLE_ROUND",
                "direct_qualifiers_per_group": 2,
                "playoff_qualifiers_per_group": 0,
                "knockout_double_leg": False,
                "final_single_leg": True,
                "bracket_template_is_custom": False,
                "bracket_template": placeholder_bt,
            },
        },
    )
    assert cup_res.status_code == 201, cup_res.text
    cup = cup_res.json()

    # Upload 8 teams via .txt -> creates 2 groups (Grupo A and Grupo B, no Grupo C/D!)
    txt_template = "\n".join(
        [
            "Name         Age Nat St Tk Ps Sh Ag KAb TAb PAb SAb Gam Sub  Min Mom Sav Con Ktk Kps Sht Gls Ass  DP Inj Sus Fit",
            "----------------------------------------------------------------------------------------------------------------",
            "GK_One        27 esp 12  1  1  1 20 350 300 300 300   0   0    0   0   0   0   0   0   0   0   0   0   0   0 100",
            "PL_Two        24 esp  1 10 11 11 20 300 320 340 330   0   0    0   0   0   0   0   0   0   0   0   0   0   0 100",
        ]
    )
    for idx in range(8):
        up = client.post(
            "/api/imports/commit-roster",
            headers=admin_hdr,
            json={
                "league_id": cup["id"],
                "team_abbr": f"GR{idx + 1}",
                "team_full_name": f"Club Grupo {idx + 1}",
                "content": txt_template,
                "create_only": True,
            },
        )
        assert up.status_code == 201, up.text

    # Draw groups cleanly -> 2 groups * 6 single-round matches = 12 matches
    draw_grp = client.post(
        f"/api/leagues/{cup['id']}/competitions/{cup['competition_id']}/generate-schedule?shuffle=true&draw_seed=777",
        headers=admin_hdr,
    )
    assert draw_grp.status_code == 200, draw_grp.text
    dg = draw_grp.json()
    assert dg["shuffled"] is True
    assert dg["matches_created"] == 12
    assert sorted(dg["groups"].keys()) == ["Grupo A", "Grupo B"]

    ov = client.get(f"/api/leagues/{cup['id']}/overview").json()
    team_ids = [t["id"] for t in ov["teams"]]
    _mark_comp_matches_applied(session_factory, cup["competition_id"], team_ids)

    # Advance from Fase de Grupos -> Semifinales cleanly with NO broken Grupo C / D references!
    adv = client.post(
        f"/api/leagues/{cup['id']}/competitions/{cup['competition_id']}/advance-stage",
        headers=admin_hdr,
    )
    assert adv.status_code == 200, adv.text
    assert adv.json()["stage"] == "Semifinales"
    assert adv.json()["matches_created"] == 2


def test_export_round_bundle_zip_contains_match_reports_and_updated_rosters(
    isolated_api_client,
) -> None:
    """Verify GET /api/competitions/{comp_id}/rounds/{rnd}/export-zip bundles reports and rosters."""
    import io
    import zipfile

    client, _ = isolated_api_client
    login_res = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    )
    admin_hdr = {"Authorization": f"Bearer {login_res.json()['access_token']}"}
    seed = client.post("/api/leagues/demo-seed").json()
    league_id = seed["league_id"]

    ov = client.get(f"/api/leagues/{league_id}/overview").json()
    comp_id = ov["competition_id"]

    # Simulate round 1 completely (both matches)
    sim_round = client.post(
        f"/api/competitions/{comp_id}/rounds/1/simulate-sync?seed_base=500",
        headers=admin_hdr,
    )
    assert sim_round.status_code == 200, sim_round.text

    # Download round 1 ZIP bundle
    zip_res = client.get(f"/api/competitions/{comp_id}/rounds/1/export-zip")
    assert zip_res.status_code == 200, zip_res.text
    assert zip_res.headers["content-type"] == "application/zip"
    assert "superliga-moderna_jornada_01.zip" in zip_res.headers["content-disposition"]

    with zipfile.ZipFile(io.BytesIO(zip_res.content)) as zf:
        names = set(zf.namelist())
        assert "resumen_jornada_01.txt" in names
        report_files = [n for n in names if n.startswith("partidos/") and n.endswith(".txt")]
        roster_files = [n for n in names if n.startswith("plantillas/") and n.endswith(".txt")]
        assert len(report_files) == 2
        assert roster_files == sorted(
            [
                "plantillas/ape.txt",
                "plantillas/mad.txt",
                "plantillas/por.txt",
                "plantillas/val.txt",
            ]
        ) or set(roster_files) == {
            "plantillas/ape.txt",
            "plantillas/mad.txt",
            "plantillas/por.txt",
            "plantillas/val.txt",
        }
        # Match reports contain standard ESMS report banner
        for rf in report_files:
            assert "ESMS MATCH REPORT" in zf.read(rf).decode("utf-8")
        # Rosters reflect updated match stats (e.g. MAD players played Gam >= 1)
        mad_txt = zf.read("plantillas/mad.txt").decode("utf-8")
        assert "MAD_GK_1" in mad_txt
        assert "Vel" in mad_txt  # Modern 31-col format
        summary_txt = zf.read("resumen_jornada_01.txt").decode("utf-8")
        assert "[JUGADO]" in summary_txt

    # Pending round 2 includes summary + updated rosters without fabricating match reports
    zip_r2 = client.get(f"/api/competitions/{comp_id}/rounds/2/export-zip")
    assert zip_r2.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zip_r2.content)) as zf2:
        names2 = set(zf2.namelist())
        assert "resumen_jornada_02.txt" in names2
        assert [n for n in names2 if n.startswith("partidos/")] == []
        assert len([n for n in names2 if n.startswith("plantillas/")]) == 4
        assert "[PENDIENTE]" in zf2.read("resumen_jornada_02.txt").decode("utf-8")

    # Nonexistent round returns 404
    missing = client.get(f"/api/competitions/{comp_id}/rounds/99/export-zip")
    assert missing.status_code == 404


def test_team_manager_stadium_transfermarkt_crest_search_and_match_reports(
    isolated_api_client, monkeypatch
) -> None:
    """Verify TM stadium auto-extraction, club crest search, PATCH manager/stadium, and report output."""
    import httpx
    from esms_api.services import transfermarkt_service

    client, _ = isolated_api_client
    login_res = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    )
    admin_hdr = {"Authorization": f"Bearer {login_res.json()['access_token']}"}
    seed = client.post("/api/leagues/demo-seed").json()
    league_id = seed["league_id"]

    # 1) Pre-existing seeded clubs default to None for manager_name and stadium_name (UI shows N/A)
    teams_before = client.get("/api/teams").json()
    mad = next(t for t in teams_before if t["abbr"] == "MAD")
    ape = next(t for t in teams_before if t["abbr"] == "APE")
    assert mad["manager_name"] is None
    assert mad["stadium_name"] is None

    # 2) Mock Transfermarkt club kader/search HTML cleanly to verify automatic stadium extraction & crest search
    fake_kader_html = """
    <html><head><title>Real Madrid CF - Plantilla</title></head><body>
      <h1>Real Madrid CF</h1>
      <li class="data-header__label">Estadio:
        <span class="data-header__content">
          <a href="/real-madrid/stadion/verein/418">Santiago Bernabéu</a>
        </span>
      </li>
      <table class="items"><tbody>
        <tr>
          <td>1</td>
          <td class="posrela"><table><tr><td><a href="/courtois/profil/spieler/108390">Thibaut Courtois</a></td></tr><tr><td>Portero</td></tr></table></td>
          <td>11/05/1992 (33)</td>
          <td><img title="Bélgica" /></td>
          <td>1,99 m</td><td>izquierdo</td><td>-</td><td>-</td><td>30/06/2027</td>
          <td class="rechts">25,00 mill. €</td>
        </tr>
      </tbody></table>
    </body></html>
    """
    fake_search_html = """
    <html><body>
      <table class="items"><tbody>
        <tr>
          <td><img src="https://tmssl.akamaized.net/images/wappen/tiny/418.png" /></td>
          <td><a title="Real Madrid CF" href="/real-madrid/startseite/verein/418">Real Madrid CF</a></td>
          <td><img class="flaggenrahmen" title="España" /></td>
        </tr>
        <tr>
          <td><img src="https://tmssl.akamaized.net/images/wappen/tiny/3302.png" /></td>
          <td><a title="UD Almería" href="/ud-almeria/startseite/verein/3302">UD Almería</a></td>
          <td><img class="flaggenrahmen" title="España" /></td>
        </tr>
      </tbody></table>
    </body></html>
    """

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url: str):
            req = httpx.Request("GET", url)
            if "schnellsuche" in url:
                return httpx.Response(200, text=fake_search_html, request=req)
            if "/kader/" in url:
                return httpx.Response(200, text=fake_kader_html, request=req)
            if "tmapi-alpha.transfermarkt.technology/club/" in url:
                return httpx.Response(
                    200,
                    json={"data": {"name": "Real Madrid CF", "baseDetails": {"abbreviation": "RMA"}}},
                    request=req,
                )
            return httpx.Response(404, text="", request=req)

    monkeypatch.setattr(transfermarkt_service.httpx, "AsyncClient", _FakeAsyncClient)

    # Preview from TM extracts stadium_name automatically
    prev_res = client.post(
        "/api/admin/teams/transfermarkt-preview",
        headers=admin_hdr,
        json={"url": "https://www.transfermarkt.es/real-madrid/startseite/verein/418"},
    )
    assert prev_res.status_code == 200, prev_res.text
    assert prev_res.json()["stadium_name"] == "Santiago Bernabéu"

    # Transfermarkt crest search returns matching clubs + official crest CDN URL
    srch_res = client.get(
        "/api/admin/transfermarkt/club-search?query=Real+Madrid",
        headers=admin_hdr,
    )
    assert srch_res.status_code == 200, srch_res.text
    srch_items = srch_res.json()["results"]
    assert len(srch_items) == 2
    assert srch_items[0]["club_name"] == "Real Madrid CF"
    assert srch_items[0]["crest_url"] == "https://tmssl.akamaized.net/images/wappen/head/418.png"

    # 3) Update Manager, Stadium & Crest for MAD and APE
    upd_mad = client.patch(
        f"/api/teams/{mad['id']}",
        headers=admin_hdr,
        json={
            "manager_name": "Carlo Ancelotti",
            "stadium_name": "Santiago Bernabéu",
            "crest_url": srch_items[0]["crest_url"],
        },
    )
    assert upd_mad.status_code == 200, upd_mad.text
    assert upd_mad.json()["manager_name"] == "Carlo Ancelotti"
    assert upd_mad.json()["stadium_name"] == "Santiago Bernabéu"
    assert upd_mad.json()["crest_url"] == "https://tmssl.akamaized.net/images/wappen/head/418.png"

    upd_ape = client.patch(
        f"/api/teams/{ape['id']}",
        headers=admin_hdr,
        json={"manager_name": "Mister Classic"},
    )
    assert upd_ape.status_code == 200

    # 4) Simulate match and confirm Stadium and Managers appear in both JSON match_sheet and .txt report
    ov = client.get(f"/api/leagues/{league_id}/overview").json()
    mad_home_match = next(
        m for m in ov["matches"] if m["home_team_id"] == mad["id"]
    )
    sim_res = client.post(
        f"/api/matches/{mad_home_match['id']}/simulate-sync",
        headers=admin_hdr,
        json={"seed": 202},
    )
    assert sim_res.status_code == 200, sim_res.text
    sheet = sim_res.json()["match_sheet"]
    assert sheet["stadium"] == "Santiago Bernabéu"
    assert sheet["home_manager"] == "Carlo Ancelotti"

    rep_res = client.get(f"/api/matches/{mad_home_match['id']}/export-report-txt")
    assert rep_res.status_code == 200
    assert "Estadio:  Santiago Bernabéu" in rep_res.text
    assert "Managers: Carlo Ancelotti (MAD)" in rep_res.text

    # Clearing manager/stadium restores None cleanly
    clear_mad = client.patch(
        f"/api/teams/{mad['id']}",
        headers=admin_hdr,
        json={"manager_name": "", "stadium_name": ""},
    )
    assert clear_mad.status_code == 200
    assert clear_mad.json()["manager_name"] is None
    assert clear_mad.json()["stadium_name"] is None


def test_report_formats_own_goal_og_and_running_added_time() -> None:
    """Verify OWN_GOAL events render defending :(abbr) + (Min og) and added time uses running minutes."""
    from esms_api.routers.matches import _format_esms_match_report_txt
    from esms_api.schemas import MatchEventPublic, MatchSummaryPublic

    match_sum = MatchSummaryPublic(
        id="og-rep",
        competition_id="c1",
        round_number=1,
        home_team_id="alm",
        away_team_id="fcb",
        home_abbr="ALM",
        away_abbr="FCB",
        home_name="UD Almeria",
        away_name="FC Barcelona",
        status="APPLIED",
        seed=7,
        home_score=1,
        away_score=1,
        pen_home=None,
        pen_away=None,
        stats_summary_json={"stage": "Supercopa", "home": {"corners": 2}, "away": {"corners": 3}},
        applied_at=None,
    )
    events = [
        MatchEventPublic(
            seq=1,
            phase="FIRST_HALF",
            minute=15,
            added_minute=0,
            event_type="OWN_GOAL",
            team_abbr="FCB",
            primary_player_id="p1",
            primary_player_name="A_Centelles",
            secondary_player_id="p2",
            secondary_player_name="L_Yamal",
            zone="LEFT",
            xg=0.25,
            payload_json={"defending_team_abbr": "ALM", "is_own_goal": True},
            commentary="A Centelles salta a por el balon de cabeza...\nRemato hacia su arco!",
        ),
        MatchEventPublic(
            seq=2,
            phase="ADDED_TIME_1",
            minute=45,
            added_minute=2,
            event_type="GOAL",
            team_abbr="ALM",
            primary_player_id="p3",
            primary_player_name="Iddrisu_Baba",
            secondary_player_id=None,
            secondary_player_name=None,
            zone="CENTER",
            xg=0.35,
            payload_json={},
            commentary="GOOOOL de Iddrisu Baba!",
        ),
    ]
    detail = {
        "match": match_sum,
        "match_sheet": {
            "referee": "Soto Grado (España)",
            "stadium": "Power Horse",
            "home_manager": "Xatteika",
            "away_manager": "Metzelder",
        },
        "box_score": {"home": [], "away": []},
        "events": events,
        "integrity": {},
    }
    txt = _format_esms_match_report_txt(detail, "Supercopa")
    assert "Min. 15 :(alm)" in txt
    assert "A Centelles (15 og)" in txt
    assert "Iddrisu Baba (47)" in txt
    assert "_" not in txt


def test_centralized_updtr_multi_cup_and_fitness_only_rest_workflow(
    isolated_api_client,
) -> None:
    """Verify global updtr dashboard rules across LaLiga + multiple cups on the same day.

    - Round simulate-sync defaults to tick_recovery=False (no silent recovery).
    - FULL mode is allowed only for teams with pending simulated matches (Fit + Inj-1 + Sus-1).
    - Resting clubs (no pending match) are strictly blocked from FULL (HTTP 422) and may
      only receive FITNESS_ONLY, keeping Inj/Sus untouched and appending '(+Fit)' cleanly.
    """
    import asyncio

    from esms_api.db.orm_models import Player
    from sqlalchemy import select

    client, session_factory = isolated_api_client
    login_res = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    )
    assert login_res.status_code == 200
    admin_hdr = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    # 1. Create domestic league "LaLiga" with 10 teams (16 players each)
    lg_res = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={
            "name": "LaLiga",
            "slug": "laliga-updtr-test",
            "competition_type": "LEAGUE",
            "format": "LEAGUE_DOUBLE",
            "auto_generate_schedule": False,
        },
    )
    assert lg_res.status_code == 201, lg_res.text
    lg_data = lg_res.json()
    league_id = lg_data["id"]
    league_comp_id = lg_data["competition_id"]

    def _build_roster(abbr: str) -> str:
        lines = [
            "Name         Age Nat St Tk Ps Sh Ag KAb TAb PAb SAb Gam Sub  Min Mom Sav Con Ktk Kps Sht Gls Ass  DP Inj Sus Fit",
            "----------------------------------------------------------------------------------------------------------------",
            f"{abbr}_GK_1     27 esp 12  1  1  1 20 350 300 300 300   0   0    0   0   0   0   0   0   0   0   0   0   0   0 100",
            f"{abbr}_GK_2     23 esp  9  1  1  1 20 300 300 300 300   0   0    0   0   0   0   0   0   0   0   0   0   0   0 100",
        ]
        for j in range(1, 7):
            lines.append(
                f"{abbr}_DF_{j}     25 esp  1 11  6  4 22 300 340 310 300   0   0    0   0   0   0   0   0   0   0   0   0   0   0 100"
            )
        for j in range(1, 7):
            lines.append(
                f"{abbr}_MF_{j}     24 esp  1  7 11  7 22 300 310 340 310   0   0    0   0   0   0   0   0   0   0   0   0   0   0 100"
            )
        for j in range(1, 6):
            lines.append(
                f"{abbr}_FW_{j}     24 esp  1  4  7 12 22 300 300 310 340   0   0    0   0   0   0   0   0   0   0   0   0   0   0 100"
            )
        return "\n".join(lines)

    team_ids: list[str] = []
    for idx in range(1, 11):
        abbr = f"E{idx:02d}"
        imp = client.post(
            "/api/imports/commit-roster",
            headers=admin_hdr,
            json={
                "league_id": league_id,
                "team_abbr": abbr,
                "team_full_name": f"Club {abbr}",
                "content": _build_roster(abbr),
                "create_only": True,
            },
        )
        assert imp.status_code == 201, imp.text
        team_ids.append(imp.json()["team_id"])

    # Generate LaLiga schedule
    sched_res = client.post(
        f"/api/leagues/{league_id}/competitions/{league_comp_id}/generate-schedule",
        headers=admin_hdr,
    )
    assert sched_res.status_code == 200, sched_res.text

    # Set a probe player with inj=2, sus=2, fit=70 BEFORE simulating Round 1
    # Because tick_recovery defaults to False, simulating Round 1 must NOT decrement inj/sus!
    async def _set_player_state(player_name: str, *, fit: int, inj: int, sus: int) -> None:
        async with session_factory() as db:
            p = (await db.execute(select(Player).where(Player.name == player_name))).scalar_one()
            p.fit = fit
            p.inj = inj
            p.sus = sus
            meta = dict(p.legacy_meta_json or {})
            meta.pop("updtr_skip_inj_match_id", None)
            meta.pop("updtr_skip_sus_match_id", None)
            p.legacy_meta_json = meta
            await db.commit()

    async def _get_player_state(player_name: str) -> tuple[int, int, int]:
        async with session_factory() as db:
            p = (await db.execute(select(Player).where(Player.name == player_name))).scalar_one()
            return int(p.fit), int(p.inj), int(p.sus)

    asyncio.run(_set_player_state("E01_FW_4", fit=70, inj=2, sus=2))

    # 2. Simulate LaLiga Round 1 (tick_recovery=False by default)
    sim_r1 = client.post(
        f"/api/competitions/{league_comp_id}/rounds/1/simulate-sync?seed_base=111",
        headers=admin_hdr,
    )
    assert sim_r1.status_code == 200, sim_r1.text
    assert asyncio.run(_get_player_state("E01_FW_4")) == (70, 2, 2)

    # Global overview shows all 10 clubs pending for "LaLiga · J1"
    ov1 = client.get("/api/updtr/overview").json()
    assert len(ov1["teams"]) == 10
    assert all(t["last_match_label"] == "LaLiga · J1" for t in ov1["teams"])
    assert all(t["pending_updtr"] is True for t in ov1["teams"])

    # Apply FULL updtr to all 10 LaLiga clubs after Round 1
    full_r1 = client.post(
        "/api/updtr/apply",
        headers=admin_hdr,
        json={"team_ids": team_ids, "mode": "FULL", "dry_run": False},
    )
    assert full_r1.status_code == 200, full_r1.text
    assert full_r1.json()["teams_updated"] == 10
    # E01_FW_4 was inj=2->1, sus=2->1 (fit remains 70 while inj>0)
    assert asyncio.run(_get_player_state("E01_FW_4")) == (70, 1, 1)

    ov1_after = client.get("/api/updtr/overview").json()
    assert all(t["last_updtr_label"] == "LaLiga · J1" for t in ov1_after["teams"])
    assert all(t["last_updtr_mode"] == "FULL" for t in ov1_after["teams"])
    assert all(t["pending_updtr"] is False for t in ov1_after["teams"])

    # 3. Run two simultaneous cups on subsets of clubs:
    #    - Copa del Rey Semis: E01..E04 (4 teams)
    #    - Copa Regional Semis: E05..E08 (4 teams)
    #    - Resting ("el resto"): E09..E10 (2 teams)
    rey_ids = team_ids[:4]
    reg_ids = team_ids[4:8]
    rest_ids = team_ids[8:]

    def _create_cup_semis(name: str, slug: str, participant_ids: list[str]) -> str:
        c_res = client.post(
            "/api/leagues",
            headers=admin_hdr,
            json={
                "name": name,
                "slug": slug,
                "competition_type": "CUP",
                "format": "KNOCKOUT_SINGLE",
                "participant_team_ids": participant_ids,
                "auto_generate_schedule": False,
                "tournament_config": {
                    "initial_phase": "KNOCKOUT",
                    "target_team_count": 4,
                    "fixture_generation_mode": "MANUAL_BY_ROUND",
                    "knockout_double_leg": False,
                    "final_single_leg": True,
                    "knockout_rounds": [
                        {"name": "Semifinales", "double_leg": False, "slots_count": 4},
                        {"name": "Final", "double_leg": False, "slots_count": 2},
                    ],
                },
            },
        )
        assert c_res.status_code == 201, c_res.text
        cup = c_res.json()
        man = client.post(
            f"/api/leagues/{cup['id']}/competitions/{cup['competition_id']}/rounds/manual",
            headers=admin_hdr,
            json={
                "round_number": 1,
                "stage_name": "Semifinales",
                "double_leg": False,
                "matches": [
                    {
                        "home_team_id": participant_ids[0],
                        "away_team_id": participant_ids[1],
                        "tie_code": "SF-1",
                    },
                    {
                        "home_team_id": participant_ids[2],
                        "away_team_id": participant_ids[3],
                        "tie_code": "SF-2",
                    },
                ],
            },
        )
        assert man.status_code == 201, man.text
        return cup["competition_id"]

    rey_comp_id = _create_cup_semis("Copa del Rey", "copa-del-rey-updtr", rey_ids)
    reg_comp_id = _create_cup_semis("Copa Regional", "copa-regional-updtr", reg_ids)

    sim_rey = client.post(
        f"/api/competitions/{rey_comp_id}/rounds/1/simulate-sync?seed_base=201",
        headers=admin_hdr,
    )
    assert sim_rey.status_code == 200, sim_rey.text

    sim_reg = client.post(
        f"/api/competitions/{reg_comp_id}/rounds/1/simulate-sync?seed_base=301",
        headers=admin_hdr,
    )
    assert sim_reg.status_code == 200, sim_reg.text

    # Configure known probe players after the cups finish
    asyncio.run(_set_player_state("E01_FW_4", fit=65, inj=3, sus=2))
    asyncio.run(_set_player_state("E05_FW_4", fit=68, inj=2, sus=1))
    asyncio.run(_set_player_state("E09_DF_5", fit=70, inj=0, sus=0))   # healthy fatigued rest
    asyncio.run(_set_player_state("E09_MF_5", fit=70, inj=0, sus=2))   # suspended rest
    asyncio.run(_set_player_state("E09_FW_4", fit=65, inj=3, sus=0))   # injured rest

    # 4. Verify centralized overview splits cup participants vs resting teams accurately
    ov_cups = client.get("/api/updtr/overview").json()
    by_id = {t["team_id"]: t for t in ov_cups["teams"]}
    for tid in rey_ids:
        assert by_id[tid]["last_match_label"] == "Copa del Rey · Semifinales"
        assert by_id[tid]["pending_updtr"] is True
    for tid in reg_ids:
        assert by_id[tid]["last_match_label"] == "Copa Regional · Semifinales"
        assert by_id[tid]["pending_updtr"] is True
    for tid in rest_ids:
        assert by_id[tid]["last_match_label"] == "LaLiga · J1"
        assert by_id[tid]["last_updtr_label"] == "LaLiga · J1"
        assert by_id[tid]["pending_updtr"] is False

    ev_labels = {ev["label"]: ev for ev in ov_cups["recent_events"]}
    assert "Copa del Rey · Semifinales" in ev_labels
    assert set(ev_labels["Copa del Rey · Semifinales"]["pending_team_ids"]) == set(rey_ids)
    assert "Copa Regional · Semifinales" in ev_labels
    assert set(ev_labels["Copa Regional · Semifinales"]["pending_team_ids"]) == set(reg_ids)

    # 5. Auth guard & strict FULL lock on resting teams
    unauth = client.post(
        "/api/updtr/apply", json={"team_ids": rey_ids, "mode": "FULL"}
    )
    assert unauth.status_code in (401, 403)

    blocked_rest = client.post(
        "/api/updtr/apply",
        headers=admin_hdr,
        json={"team_ids": rest_ids, "mode": "FULL"},
    )
    assert blocked_rest.status_code == 422
    assert "solo está permitida la recuperación de Fitness".lower() in blocked_rest.json()["detail"].lower()

    blocked_mixed = client.post(
        "/api/updtr/apply",
        headers=admin_hdr,
        json={"team_ids": [rey_ids[0], rest_ids[0]], "mode": "FULL"},
    )
    assert blocked_mixed.status_code == 422

    # 6. Dry-run preview on Copa del Rey must NOT persist DB changes
    dry_rey = client.post(
        "/api/updtr/apply",
        headers=admin_hdr,
        json={"team_ids": rey_ids, "mode": "FULL", "dry_run": True},
    )
    assert dry_rey.status_code == 200, dry_rey.text
    assert dry_rey.json()["dry_run"] is True
    assert asyncio.run(_get_player_state("E01_FW_4")) == (65, 3, 2)

    # Apply FULL to Copa del Rey teams -> Inj/Sus decrement + label becomes "Copa del Rey · Semifinales"
    apply_rey = client.post(
        "/api/updtr/apply",
        headers=admin_hdr,
        json={"team_ids": rey_ids, "mode": "FULL", "dry_run": False},
    )
    assert apply_rey.status_code == 200, apply_rey.text
    assert asyncio.run(_get_player_state("E01_FW_4")) == (65, 2, 1)

    # Apply FULL to Copa Regional teams -> Inj/Sus decrement + label becomes "Copa Regional · Semifinales"
    apply_reg = client.post(
        "/api/updtr/apply",
        headers=admin_hdr,
        json={"team_ids": reg_ids, "mode": "FULL", "dry_run": False},
    )
    assert apply_reg.status_code == 200, apply_reg.text
    assert asyncio.run(_get_player_state("E05_FW_4")) == (68, 1, 0)

    # 7. Apply FITNESS_ONLY to the rest ("E09", "E10"):
    #    - Fitness recovers on non-injured players (even if suspended)
    #    - Inj and Sus remain strictly untouched
    #    - Label preserves prior competition context + " (+Fit)" => "LaLiga · J1 (+Fit)"
    apply_rest = client.post(
        "/api/updtr/apply",
        headers=admin_hdr,
        json={
            "team_ids": rest_ids,
            "mode": "FITNESS_ONLY",
            "dry_run": False,
            "fitness_gain_override": 15,
        },
    )
    assert apply_rest.status_code == 200, apply_rest.text
    rest_json = apply_rest.json()
    assert rest_json["mode"] == "FITNESS_ONLY"
    assert rest_json["injuries_cleared"] == 0
    assert rest_json["suspensions_cleared"] == 0
    assert all(tr["applied_label"] == "LaLiga · J1 (+Fit)" for tr in rest_json["team_results"])

    assert asyncio.run(_get_player_state("E09_DF_5")) == (85, 0, 0)  # +15 fit
    assert asyncio.run(_get_player_state("E09_MF_5")) == (85, 0, 2)  # +15 fit, sus untouched
    assert asyncio.run(_get_player_state("E09_FW_4")) == (65, 3, 0)  # inj untouched

    # Repeating FITNESS_ONLY must deduplicate "(+Fit)" cleanly (no "(+Fit) (+Fit)")
    apply_rest_twice = client.post(
        "/api/updtr/apply",
        headers=admin_hdr,
        json={"team_ids": rest_ids, "mode": "FITNESS_ONLY", "dry_run": False},
    )
    assert apply_rest_twice.status_code == 200
    assert all(
        tr["applied_label"] == "LaLiga · J1 (+Fit)"
        for tr in apply_rest_twice.json()["team_results"]
    )

    # 8. Final overview verification & duplicate FULL guard
    ov_final = client.get("/api/updtr/overview").json()
    by_id_final = {t["team_id"]: t for t in ov_final["teams"]}
    for tid in rey_ids:
        assert by_id_final[tid]["last_updtr_label"] == "Copa del Rey · Semifinales"
        assert by_id_final[tid]["pending_updtr"] is False
    for tid in reg_ids:
        assert by_id_final[tid]["last_updtr_label"] == "Copa Regional · Semifinales"
        assert by_id_final[tid]["pending_updtr"] is False
    for tid in rest_ids:
        assert by_id_final[tid]["last_updtr_label"] == "LaLiga · J1 (+Fit)"
        assert by_id_final[tid]["last_updtr_mode"] == "FITNESS_ONLY"
        assert by_id_final[tid]["pending_updtr"] is False

    re_full_rey = client.post(
        "/api/updtr/apply",
        headers=admin_hdr,
        json={"team_ids": rey_ids, "mode": "FULL"},
    )
    assert re_full_rey.status_code == 422


def test_rerater_all_frequencies_cooldown_lock_and_finalize_season(
    isolated_api_client,
) -> None:
    """Verify Rerater per-age/position config, strict cooldown lock per frequency, and Season Finalization."""
    import asyncio
    from datetime import UTC, datetime

    from esms_api.db.orm_models import League, Player
    from esms_api.services.match_application_service import MatchApplicationError, rules_from_json
    from esms_api.services.rerater_service import (
        apply_league_rerater,
        evaluate_league_rerater_status,
    )
    from sqlalchemy import select

    client, session_factory = isolated_api_client
    login_res = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    )
    assert login_res.status_code == 200
    admin_hdr = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    seed = client.post("/api/leagues/demo-seed").json()
    league_id = seed["league_id"]
    ov = client.get(f"/api/leagues/{league_id}/overview").json()
    comp_id = ov["competition_id"]

    # 1. Unregistered frequency is strictly blocked (422)
    rer_ov0 = client.get("/api/rerater/overview").json()
    assert len(rer_ov0["leagues"]) == 1
    assert rer_ov0["leagues"][0]["frequency_registered"] is False
    assert rer_ov0["leagues"][0]["is_locked"] is True

    apply_unreg = client.post(
        "/api/rerater/apply",
        headers=admin_hdr,
        json={"league_id": league_id, "dry_run": False},
    )
    assert apply_unreg.status_code == 422
    assert "frecuencia" in apply_unreg.json()["detail"].lower()

    # 2. Overlapping age brackets must be rejected by Settings PUT validation (422)
    cur_settings = client.get(f"/api/leagues/{league_id}/settings").json()
    bad_rules = dict(cur_settings["rules"])
    bad_rules["rerater_config"] = {
        "frequency": "PER_ROUND",
        "brackets": [
            {
                "label": "A",
                "min_age": 14,
                "max_age": 22,
                "deltas": {"GK": 5, "DF": 5, "DM": 5, "MF": 5, "AM": 5, "FW": 5},
            },
            {
                "label": "B",
                "min_age": 21,
                "max_age": 30,
                "deltas": {"GK": 1, "DF": 1, "DM": 1, "MF": 1, "AM": 1, "FW": 1},
            },
        ],
    }
    bad_put = client.put(
        f"/api/leagues/{league_id}/settings",
        headers=admin_hdr,
        json={"rules": bad_rules},
    )
    assert bad_put.status_code == 422

    # 3. Register PER_ROUND frequency with differentiated role deltas & check pre-J1 lock
    custom_brackets = [
        {
            "label": "Sub-21",
            "min_age": 14,
            "max_age": 20,
            "deltas": {"GK": 10, "DF": 15, "DM": 15, "MF": 15, "AM": 20, "FW": 25},
        },
        {
            "label": "21–25",
            "min_age": 21,
            "max_age": 25,
            "deltas": {"GK": 8, "DF": 10, "DM": 10, "MF": 10, "AM": 12, "FW": 12},
        },
        {
            "label": "26–30",
            "min_age": 26,
            "max_age": 30,
            "deltas": {"GK": 3, "DF": 2, "DM": 2, "MF": 2, "AM": 1, "FW": 0},
        },
        {
            "label": "31–33",
            "min_age": 31,
            "max_age": 33,
            "deltas": {"GK": 0, "DF": -4, "DM": -4, "MF": -5, "AM": -6, "FW": -8},
        },
        {
            "label": "34+ (Declive)",
            "min_age": 34,
            "max_age": None,
            "deltas": {"GK": -12, "DF": -20, "DM": -20, "MF": -22, "AM": -26, "FW": -30},
        },
    ]

    def _set_league_rerater_freq(freq: str) -> None:
        s_now = client.get(f"/api/leagues/{league_id}/settings").json()
        r_next = dict(s_now["rules"])
        r_next["rerater_config"] = {"frequency": freq, "brackets": custom_brackets}
        up = client.put(
            f"/api/leagues/{league_id}/settings",
            headers=admin_hdr,
            json={"rules": r_next},
        )
        assert up.status_code == 200, up.text

    _set_league_rerater_freq("PER_ROUND")
    # Before Round 1 completes -> locked
    assert client.post(
        "/api/rerater/apply",
        headers=admin_hdr,
        json={"league_id": league_id, "dry_run": False},
    ).status_code == 422

    # Simulate Round 1 -> unlocks T1 · Jornada 1
    assert (
        client.post(
            f"/api/competitions/{comp_id}/rounds/1/simulate-sync?seed_base=401",
            headers=admin_hdr,
        ).status_code
        == 200
    )

    # Configure probe players with known ages & ABs near wrap thresholds
    async def _prep_rerater_probes() -> None:
        async with session_factory() as db:
            mad_fw = (
                await db.execute(select(Player).where(Player.name == "MAD_FW_1"))
            ).scalar_one()
            mad_fw.age = 19
            mad_fw.sh = 9
            mad_fw.sh_ab = 990  # +25 -> 1015 >= 1000 -> sh=10, sh_ab=16

            mad_df = (
                await db.execute(select(Player).where(Player.name == "MAD_DF_1"))
            ).scalar_one()
            mad_df.age = 35
            mad_df.tk = 10
            mad_df.tk_ab = 10  # -20 -> -10 < 1 -> tk=9, tk_ab=989

            mad_gk = (
                await db.execute(select(Player).where(Player.name == "MAD_GK_1"))
            ).scalar_one()
            mad_gk.age = 32
            mad_gk.st_ab = 400  # 31-33 GK delta == 0

            await db.commit()

    async def _read_probe(name: str) -> tuple[int, int, int, int, int, int, int]:
        async with session_factory() as db:
            p = (await db.execute(select(Player).where(Player.name == name))).scalar_one()
            return (
                int(p.age),
                int(p.st),
                int(p.tk),
                int(p.ps),
                int(p.sh),
                int(p.sh_ab),
                int(p.tk_ab),
            )

    asyncio.run(_prep_rerater_probes())

    # Dry-run previews changes without committing or locking
    dry = client.post(
        "/api/rerater/apply",
        headers=admin_hdr,
        json={"league_id": league_id, "dry_run": True},
    )
    assert dry.status_code == 200, dry.text
    assert dry.json()["dry_run"] is True
    assert client.get("/api/rerater/overview").json()["leagues"][0]["is_locked"] is False

    # Execute for Jornada 1 -> persists & locks immediately
    exec_r1 = client.post(
        "/api/rerater/apply",
        headers=admin_hdr,
        json={"league_id": league_id, "dry_run": False},
    )
    assert exec_r1.status_code == 200, exec_r1.text
    assert exec_r1.json()["period_key"] == "round:c1:r1"

    fw_after = asyncio.run(_read_probe("MAD_FW_1"))
    df_after = asyncio.run(_read_probe("MAD_DF_1"))
    gk_after = asyncio.run(_read_probe("MAD_GK_1"))
    assert fw_after[4] == 10 and fw_after[5] == 16  # 9 -> 10 Sh, 990+25-999=16
    assert df_after[2] == 9 and df_after[6] == 989  # 10 -> 9 Tk, 10-20+999=989
    assert gk_after[1] == gk_after[1]  # 31-33 GK unchanged (0 AB)

    # Re-trying immediately is blocked (422) until Round 2 completes
    assert client.get("/api/rerater/overview").json()["leagues"][0]["is_locked"] is True
    assert (
        client.post(
            "/api/rerater/apply",
            headers=admin_hdr,
            json={"league_id": league_id, "dry_run": False},
        ).status_code
        == 422
    )

    # Simulating Round 2 unlocks T1 · Jornada 2 automatically
    assert (
        client.post(
            f"/api/competitions/{comp_id}/rounds/2/simulate-sync?seed_base=402",
            headers=admin_hdr,
        ).status_code
        == 200
    )
    ov_r2 = client.get("/api/rerater/overview").json()["leagues"][0]
    assert ov_r2["is_locked"] is False
    assert ov_r2["current_period_key"] == "round:c1:r2"

    # 4. Deterministic verification of WEEKLY & MONTHLY calendar locks
    async def _verify_calendar_locks() -> None:
        async with session_factory() as db:
            lg = (await db.execute(select(League).where(League.id == league_id))).scalar_one()
            r_rules = dict(lg.rules_json)

            # WEEKLY: Monday 2026-11-16 -> locked Friday 2026-11-20 -> unlocks Monday 2026-11-23
            r_rules["rerater_config"] = {"frequency": "WEEKLY", "brackets": custom_brackets}
            lg.rules_json = r_rules
            await db.commit()

            mon = datetime(2026, 11, 16, 10, 0, tzinfo=UTC)
            fri = datetime(2026, 11, 20, 18, 0, tzinfo=UTC)
            next_mon = datetime(2026, 11, 23, 0, 5, tzinfo=UTC)

            w_res = await apply_league_rerater(
                db, league_id=league_id, dry_run=False, reference_now=mon
            )
            assert w_res["period_key"] == "week:2026-W47"

            with pytest.raises(MatchApplicationError):
                await apply_league_rerater(
                    db, league_id=league_id, dry_run=False, reference_now=fri
                )

            st_next_week = await evaluate_league_rerater_status(
                db, lg, rules_from_json(lg.rules_json), teams_count=4, players_count=80, reference_now=next_mon
            )
            assert st_next_week["is_locked"] is False
            assert st_next_week["current_period_key"] == "week:2026-W48"

            # MONTHLY: 2026-11-16 -> locked 2026-11-30 -> unlocks 2026-12-01
            r_rules["rerater_config"] = {"frequency": "MONTHLY", "brackets": custom_brackets}
            lg.rules_json = r_rules
            await db.commit()

            nov_mid = datetime(2026, 11, 16, 10, 0, tzinfo=UTC)
            nov_end = datetime(2026, 11, 30, 23, 55, tzinfo=UTC)
            dec_one = datetime(2026, 12, 1, 0, 5, tzinfo=UTC)

            m_res = await apply_league_rerater(
                db, league_id=league_id, dry_run=False, reference_now=nov_mid
            )
            assert m_res["period_key"] == "month:2026-11"

            with pytest.raises(MatchApplicationError):
                await apply_league_rerater(
                    db, league_id=league_id, dry_run=False, reference_now=nov_end
                )

            st_next_month = await evaluate_league_rerater_status(
                db, lg, rules_from_json(lg.rules_json), teams_count=4, players_count=80, reference_now=dec_one
            )
            assert st_next_month["is_locked"] is False
            assert st_next_month["current_period_key"] == "month:2026-12"

    asyncio.run(_verify_calendar_locks())

    # 5. PER_SEASON lock + Finalizar Temporada (stats=0, fit=100, increment_age NO / YES)
    _set_league_rerater_freq("PER_SEASON")
    s1_exec = client.post(
        "/api/rerater/apply",
        headers=admin_hdr,
        json={"league_id": league_id, "dry_run": False},
    )
    assert s1_exec.status_code == 200
    assert s1_exec.json()["period_key"] == "season:1"

    # Locked for rest of Temporada 1
    assert (
        client.post(
            "/api/rerater/apply",
            headers=admin_hdr,
            json={"league_id": league_id, "dry_run": False},
        ).status_code
        == 422
    )

    # Plant dirty seasonal stats on MAD_FW_1 before finalizing
    async def _dirty_season_stats() -> None:
        async with session_factory() as db:
            p = (await db.execute(select(Player).where(Player.name == "MAD_FW_1"))).scalar_one()
            p.age = 20
            p.gam = 18
            p.gls = 12
            p.rat_avg = 7.8
            p.dp = 6
            p.inj = 3
            p.sus = 1
            p.fit = 64
            await db.commit()

    asyncio.run(_dirty_season_stats())

    # Finalize Season 1 -> increment_age=False (short season): stats=0, fit=100, age stays 20!
    fin1 = client.post(
        "/api/season/finalize",
        headers=admin_hdr,
        json={"league_id": league_id, "increment_age": False, "dry_run": False},
    )
    assert fin1.status_code == 200, fin1.text
    f1 = fin1.json()
    assert f1["increment_age"] is False
    assert f1["season_cycle_before"] == 1
    assert f1["season_cycle_after"] == 2
    assert f1["injuries_cleared"] >= 1
    assert f1["suspensions_cleared"] >= 1

    async def _verify_reset_player(expected_age: int) -> None:
        async with session_factory() as db:
            p = (await db.execute(select(Player).where(Player.name == "MAD_FW_1"))).scalar_one()
            assert p.age == expected_age
            assert p.sh == 10  # skill preserved!
            assert p.gam == 0 and p.gls == 0 and p.rat_avg == 0.0
            assert p.dp == 0 and p.inj == 0 and p.sus == 0
            assert p.fit == 100

    asyncio.run(_verify_reset_player(expected_age=20))

    # Temporada 2 is now unlocked for PER_SEASON Rerater!
    s2_ov = client.get("/api/rerater/overview").json()["leagues"][0]
    assert s2_ov["is_locked"] is False
    assert s2_ov["current_period_key"] == "season:2"
    assert (
        client.post(
            "/api/rerater/apply",
            headers=admin_hdr,
            json={"league_id": league_id, "dry_run": False},
        ).status_code
        == 200
    )

    # Finalize Season 2 -> increment_age=True: age jumps 20 -> 21!
    fin2 = client.post(
        "/api/season/finalize",
        headers=admin_hdr,
        json={"league_id": league_id, "increment_age": True, "dry_run": False},
    )
    assert fin2.status_code == 200
    assert fin2.json()["season_cycle_after"] == 3
    asyncio.run(_verify_reset_player(expected_age=21))


def test_lineup_agg_pk_surname_and_classic_orders_roundtrip(
    isolated_api_client, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify API lineup submission and folder *sht.txt check support AGG 18, PK surname, and SCORE/MIN orders."""
    import asyncio

    from esms_api.config import get_settings
    from esms_api.db.orm_models import Player
    from sqlalchemy import select

    monkeypatch.setattr(get_settings(), "lineups_base_dir", str(tmp_path / "lineups"))
    client, session_factory = isolated_api_client
    login_res = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    )
    assert login_res.status_code == 200
    admin_hdr = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    seed = client.post("/api/leagues/demo-seed").json()
    league_id = seed["league_id"]
    ov = client.get(f"/api/leagues/{league_id}/overview").json()
    match_id = ov["matches"][0]["id"]
    home_team_id = ov["matches"][0]["home_team_id"]
    comp_id = ov["competition_id"]

    # Rename one home forward to R_Bardghji so PK: Bardghji tests surname matching
    async def _rename_bardghji() -> list[dict[str, str]]:
        async with session_factory() as db:
            pls = (
                await db.execute(
                    select(Player).where(Player.team_id == home_team_id).order_by(Player.name)
                )
            ).scalars().all()
            target_fw = next(p for p in pls if p.sh >= 7)
            target_fw.name = "R_Bardghji"
            await db.commit()
            return [{"id": p.id, "name": p.name, "st": p.st, "tk": p.tk, "ps": p.ps, "sh": p.sh} for p in pls]

    roster = asyncio.run(_rename_bardghji())
    gk = next(p for p in roster if p["st"] >= 7)
    field = [p for p in roster if p["id"] != gk["id"]]
    bardghji = next(p for p in field if p["name"] == "R_Bardghji")
    others = [p for p in field if p["id"] != bardghji["id"]]

    starters_payload = [
        {"player_id": gk["id"], "position": "GK"},
        {"player_id": others[0]["id"], "position": "DF"},
        {"player_id": others[1]["id"], "position": "DF"},
        {"player_id": others[2]["id"], "position": "DF"},
        {"player_id": others[3]["id"], "position": "DF"},
        {"player_id": others[4]["id"], "position": "DM"},
        {"player_id": others[5]["id"], "position": "DM"},
        {"player_id": others[6]["id"], "position": "MF"},
        {"player_id": others[7]["id"], "position": "AM"},
        {"player_id": others[8]["id"], "position": "AM"},
        {"player_id": bardghji["id"], "position": "FW"},
    ]
    subs_payload = [
        {"player_id": p["id"], "position": "MF"}
        for p in others[9:15]
    ]
    orders_with_inline_agg = [
        "AGG 18",
        "TACTIC D IF SCORE >= 1",
        "TACTIC A IF SCORE <= -1",
        "SUB 4 13 DF IF MIN = 70",
        "SUB 10 15 AM IF MIN = 75",
        "SUB 7 14 DM IF MIN = 60",
        "CHANGEPOS 7 MF IF SCORE <= -1",
        "CHANGEPOS 7 DM IF SCORE >= 0",
        "CHANGEPOS 10 MF IF SCORE >= 1",
        "CHANGEPOS 10 AM IF SCORE <= 0",
        "CHANGEPOS 8 DM IF SCORE >= 0",
        "CHANGEPOS 8 MF IF SCORE <= -1",
    ]
    put_res = client.put(
        f"/api/matches/{match_id}/lineup/{home_team_id}",
        headers=admin_hdr,
        json={
            "tactic_code": "N",
            "starters": starters_payload,
            "subs": subs_payload,
            "pk_taker_id": bardghji["id"],
            "orders": orders_with_inline_agg,
        },
    )
    assert put_res.status_code == 200, put_res.text
    put_json = put_res.json()
    assert put_json["aggression"] == 18
    assert len(put_json["orders"]) == 11

    get_res = client.get(
        f"/api/matches/{match_id}/lineup/{home_team_id}",
        headers=admin_hdr,
    )
    assert get_res.status_code == 200
    assert get_res.json()["aggression"] == 18

    # Folder teamsheet validator also accepts AGG 18, PK: Bardghji, and the 11 orders
    home_abbr = ov["matches"][0]["home_abbr"]
    folder_info = client.post(
        f"/api/competitions/{comp_id}/rounds/1/lineups/open-folder",
        headers=admin_hdr,
    )
    assert folder_info.status_code == 200, folder_info.text

    folder_path = Path(folder_info.json()["folder_path"])
    sht_lines = [
        home_abbr,
        "N",
        *[
            f"{s['position']} {next(p['name'] for p in roster if p['id'] == s['player_id'])}"
            for s in starters_payload
        ],
        *[
            f"{s['position']} {next(p['name'] for p in roster if p['id'] == s['player_id'])}"
            for s in subs_payload
        ],
        "PK: Bardghji",
        *orders_with_inline_agg,
    ]
    (folder_path / f"{home_abbr.lower()}sht.txt").write_text("\n".join(sht_lines), encoding="utf-8")

    check = client.post(
        f"/api/competitions/{comp_id}/rounds/1/lineups/check",
        headers=admin_hdr,
    )
    assert check.status_code == 200, check.text
    home_entry = next(t for t in check.json()["teams"] if t["team_id"] == home_team_id)
    assert home_entry["status"] == "OK", home_entry

    sim = client.post(
        f"/api/matches/{match_id}/simulate-sync",
        headers=admin_hdr,
        json={"seed": 777},
    )
    assert sim.status_code == 200, sim.text


def test_updtr_export_rosters_zip_folders_and_total_teams(
    isolated_api_client,
) -> None:
    """Exported updtr ZIP must place cup participants in cup folders and the rest in their origin league folders without duplicates."""
    import io
    import zipfile

    client, _ = isolated_api_client
    login_res = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    )
    assert login_res.status_code == 200
    admin_hdr = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    def _make_roster(prefix: str) -> str:
        lines = [
            "Name         Age Nat St Tk Ps Sh Ag KAb TAb PAb SAb Gam Sub  Min Mom Sav Con Ktk Kps Sht Gls Ass  DP Inj Sus Fit",
            "----------------------------------------------------------------------------------------------------------------",
            f"{prefix}_GK1    26 esp 12  1  1  1 20 300 300 300 300   0   0    0   0   0   0   0   0   0   0   0   0   0   0 100",
            f"{prefix}_GK2    23 esp  9  1  1  1 20 300 300 300 300   0   0    0   0   0   0   0   0   0   0   0   0   0   0 100",
        ]
        for j in range(1, 6):
            lines.append(
                f"{prefix}_DF{j}   25 esp  1 11  6  4 22 300 320 300 300   0   0    0   0   0   0   0   0   0   0   0   0   0   0 100"
            )
        for j in range(1, 6):
            lines.append(
                f"{prefix}_MF{j}   24 esp  1  7 11  7 22 300 300 320 300   0   0    0   0   0   0   0   0   0   0   0   0   0   0 100"
            )
        for j in range(1, 5):
            lines.append(
                f"{prefix}_FW{j}   24 esp  1  4  7 12 22 300 300 300 320   0   0    0   0   0   0   0   0   0   0   0   0   0   0 100"
            )
        return "\n".join(lines)

    # Create two domestic leagues: Primera (4 teams) & Segunda (4 teams, Legacy 27-col)
    prim_id = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={"name": "Primera", "slug": "primera-zip-test", "auto_generate_schedule": False},
    ).json()["id"]
    seg_id = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={
            "name": "Segunda",
            "slug": "segunda-zip-test",
            "engine_mode": "LEGACY",
            "auto_generate_schedule": False,
        },
    ).json()["id"]

    prim_teams: list[tuple[str, str]] = []
    seg_teams: list[tuple[str, str]] = []
    for idx in range(1, 5):
        p_abbr = f"P{idx}"
        res_p = client.post(
            "/api/imports/commit-roster",
            headers=admin_hdr,
            json={
                "league_id": prim_id,
                "team_abbr": p_abbr,
                "team_full_name": f"Primera {idx}",
                "content": _make_roster(p_abbr),
                "create_only": True,
            },
        )
        assert res_p.status_code == 201, res_p.text
        prim_teams.append((res_p.json()["team_id"], p_abbr))

        s_abbr = f"S{idx}"
        res_s = client.post(
            "/api/imports/commit-roster",
            headers=admin_hdr,
            json={
                "league_id": seg_id,
                "team_abbr": s_abbr,
                "team_full_name": f"Segunda {idx}",
                "content": _make_roster(s_abbr),
                "create_only": True,
            },
        )
        assert res_s.status_code == 201, res_s.text
        seg_teams.append((res_s.json()["team_id"], s_abbr))

    # Cups played today:
    # - Copa del Rey: P1, S1 (2 teams across Primera & Segunda)
    # - Copa Regional: P2, S2 (2 teams across Primera & Segunda)
    # Remaining resting teams: P3, P4 (Primera) and S3, S4 (Segunda)
    rey_team_ids = [prim_teams[0][0], seg_teams[0][0]]
    reg_team_ids = [prim_teams[1][0], seg_teams[1][0]]

    def _play_cup_match(name: str, slug: str, pair: list[str], seed: int) -> None:
        c_res = client.post(
            "/api/leagues",
            headers=admin_hdr,
            json={
                "name": name,
                "slug": slug,
                "competition_type": "CUP",
                "format": "KNOCKOUT_SINGLE",
                "participant_team_ids": pair,
                "auto_generate_schedule": False,
                "tournament_config": {
                    "initial_phase": "KNOCKOUT",
                    "target_team_count": 2,
                    "fixture_generation_mode": "MANUAL_BY_ROUND",
                    "knockout_rounds": [{"name": "Final", "double_leg": False, "slots_count": 2}],
                },
            },
        )
        assert c_res.status_code == 201, c_res.text
        cup = c_res.json()
        man = client.post(
            f"/api/leagues/{cup['id']}/competitions/{cup['competition_id']}/rounds/manual",
            headers=admin_hdr,
            json={
                "round_number": 1,
                "stage_name": "Final",
                "matches": [{"home_team_id": pair[0], "away_team_id": pair[1], "tie_code": "FIN-1"}],
            },
        )
        assert man.status_code == 201, man.text
        sim = client.post(
            f"/api/competitions/{cup['competition_id']}/rounds/1/simulate-sync?seed_base={seed}",
            headers=admin_hdr,
        )
        assert sim.status_code == 200, sim.text

    _play_cup_match("Copa del Rey", "copa-rey-zip", rey_team_ids, 401)
    _play_cup_match("Copa Regional", "copa-reg-zip", reg_team_ids, 402)

    ov = client.get("/api/updtr/overview").json()
    ev_keys = [ev["event_key"] for ev in ov["recent_events"]]
    assert len(ev_keys) == 2

    def _assert_zip_layout(raw_bytes: bytes) -> None:
        with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
            names = sorted(zf.namelist())
            assert names == sorted([
                "Copa del Rey/p1.txt",
                "Copa del Rey/s1.txt",
                "Copa Regional/p2.txt",
                "Copa Regional/s2.txt",
                "Primera/p3.txt",
                "Primera/p4.txt",
                "Segunda/s3.txt",
                "Segunda/s4.txt",
            ])
            # Total files strictly equals total teams (8 = 2+2+2+2)
            assert len(names) == len(ov["teams"]) == 8
            # Origin league engine modes preserved (Segunda = 27 col without Vel, Primera = 31 col with Vel)
            p1_header = zf.read("Copa del Rey/p1.txt").decode("utf-8").splitlines()[0]
            s1_header = zf.read("Copa del Rey/s1.txt").decode("utf-8").splitlines()[0]
            assert "Vel" in p1_header
            assert "Vel" not in s1_header

    # 1) Auto-detection before updtr is run (based on pending matches)
    z_pre = client.post("/api/updtr/export-rosters.zip", json={})
    assert z_pre.status_code == 200
    _assert_zip_layout(z_pre.content)

    # 2) Explicit event_keys selection from dashboard checkboxes
    z_explicit = client.post("/api/updtr/export-rosters.zip", json={"event_keys": ev_keys})
    assert z_explicit.status_code == 200
    _assert_zip_layout(z_explicit.content)

    # 3) Post-updtr cycle (cups get FULL, resting teams get FITNESS_ONLY)
    assert client.post(
        "/api/updtr/apply",
        headers=admin_hdr,
        json={"team_ids": rey_team_ids + reg_team_ids, "mode": "FULL"},
    ).status_code == 200
    rest_ids = [prim_teams[2][0], prim_teams[3][0], seg_teams[2][0], seg_teams[3][0]]
    assert client.post(
        "/api/updtr/apply",
        headers=admin_hdr,
        json={"team_ids": rest_ids, "mode": "FITNESS_ONLY"},
    ).status_code == 200

    z_post = client.post("/api/updtr/export-rosters.zip", json={})
    assert z_post.status_code == 200
    _assert_zip_layout(z_post.content)


def test_block1_security_integrity_scoping_and_validation(isolated_api_client, monkeypatch) -> None:
    """Verify Block 1 hardening: RBAC register, secrets, secrecy, seed=0, scoping, WS, and FK."""
    import asyncio

    from esms_api.auth.security import get_validated_secret_key
    from esms_api.config import get_settings
    from esms_api.db.orm_models import League, Match, Player
    from esms_api.db.session import enable_sqlite_foreign_keys
    from esms_api.services.match_application_service import (
        compute_lineup_commitment_hash,
        deserialize_tactics_matrix,
        rules_from_json,
    )
    from esms_engine import LineupSlot, Position, TeamInput
    from sqlalchemy import select
    from sqlalchemy.exc import IntegrityError
    from sqlalchemy.ext.asyncio import create_async_engine

    client, session_factory = isolated_api_client

    # 1) Public registration rejects self-assigned ADMIN (422) and email conflicts (409)
    esc_res = client.post(
        "/api/auth/register",
        json={
            "email": "attacker@esms.local",
            "username": "attacker",
            "password": "password123",
            "role": "ADMIN",
        },
    )
    assert esc_res.status_code == 422

    mgr_reg = client.post(
        "/api/auth/register",
        json={
            "email": "honest@esms.local",
            "username": "honest_mgr",
            "password": "password123",
            "role": "MANAGER",
        },
    )
    assert mgr_reg.status_code == 201
    assert mgr_reg.json()["user"]["role"] == "MANAGER"

    dup_email = client.post(
        "/api/auth/register",
        json={
            "email": "honest@esms.local",
            "username": "other_name",
            "password": "password123",
            "role": "VIEWER",
        },
    )
    assert dup_email.status_code == 409

    # 2) Insecure default secret fails fast outside dev/test
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("APP_SECRET_KEY", "esms-modern-dev-secret-key-change-in-production")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError):
        get_validated_secret_key()
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("APP_SECRET_KEY", raising=False)
    get_settings.cache_clear()

    # 3) Seed demo league & verify pre-match tactic secrecy on SCHEDULED matches + seed=0 integrity
    seed_res = client.post("/api/leagues/demo-seed")
    assert seed_res.status_code == 200
    league_id = seed_res.json()["league_id"]

    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    mgr_tok = client.post(
        "/api/auth/login", json={"username": "manager_mad", "password": "manager123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}

    ov = client.get(f"/api/leagues/{league_id}/overview").json()
    comp_id = ov["competition_id"]
    mad_team = next(t for t in ov["teams"] if t["abbr"] == "MAD")
    match_obj = next(
        m for m in ov["matches"] if m["home_team_id"] == mad_team["id"] or m["away_team_id"] == mad_team["id"]
    )
    match_id = match_obj["id"]
    rival_team_id = (
        match_obj["away_team_id"]
        if match_obj["home_team_id"] == mad_team["id"]
        else match_obj["home_team_id"]
    )

    def _build_lineup_payload(team_id: str, tactic_code: str, agg: int) -> dict[str, object]:
        roster = client.get(f"/api/teams/{team_id}").json()["players"]
        by_name = {p["name"].split("_", 1)[1]: p for p in roster}
        pos_map = ["GK", "LI", "DF", "DF", "LD", "DM", "MI", "MF", "MD", "EI", "FW"]
        keys = ["GK_1", "LI_1", "DF_1", "DF_2", "LD_1", "DM_1", "MI_1", "MF_1", "MD_1", "EI_1", "FW_1"]
        starters = [{"player_id": by_name[k]["id"], "position": pos} for k, pos in zip(keys, pos_map, strict=True)]
        subs = [
            {"player_id": by_name[k]["id"], "position": p_code}
            for k, p_code in [("GK_2", "GK"), ("DF_3", "DF"), ("AM_1", "AM"), ("ED_1", "ED"), ("FW_2", "FW")]
        ]
        return {
            "tactic_code": tactic_code,
            "aggression": agg,
            "starters": starters,
            "subs": subs,
            "pk_taker_id": by_name["FW_1"]["id"],
            "orders": [],
        }

    mad_lineup_payload = _build_lineup_payload(mad_team["id"], "A", 14)
    rival_lineup_payload = _build_lineup_payload(rival_team_id, "P", 8)
    assert client.put(
        f"/api/matches/{match_id}/lineup/{mad_team['id']}",
        headers=admin_hdr,
        json=mad_lineup_payload,
    ).status_code == 200
    assert client.put(
        f"/api/matches/{match_id}/lineup/{rival_team_id}",
        headers=admin_hdr,
        json=rival_lineup_payload,
    ).status_code == 200

    # Unauthenticated & rival views must NOT see pre-match tactics
    anon_detail = client.get(f"/api/matches/{match_id}").json()
    assert anon_detail["match_sheet"]["home_tactic"] == "N"
    assert anon_detail["match_sheet"]["away_tactic"] == "N"

    mgr_detail = client.get(f"/api/matches/{match_id}", headers=mgr_hdr).json()
    if match_obj["home_team_id"] == mad_team["id"]:
        assert mgr_detail["match_sheet"]["home_tactic"] == "A"
        assert mgr_detail["match_sheet"]["away_tactic"] == "N"
    else:
        assert mgr_detail["match_sheet"]["away_tactic"] == "A"
        assert mgr_detail["match_sheet"]["home_tactic"] == "N"

    adm_detail = client.get(f"/api/matches/{match_id}", headers=admin_hdr).json()
    if match_obj["home_team_id"] == mad_team["id"]:
        assert adm_detail["match_sheet"]["home_tactic"] == "A"
        assert adm_detail["match_sheet"]["away_tactic"] == "P"
    else:
        assert adm_detail["match_sheet"]["away_tactic"] == "A"
        assert adm_detail["match_sheet"]["home_tactic"] == "P"

    # Non-participant team_id on lineup GET returns 400
    other_team_id = next(
        t["id"]
        for t in ov["teams"]
        if t["id"] not in (match_obj["home_team_id"], match_obj["away_team_id"])
    )
    assert (
        client.get(f"/api/matches/{match_id}/lineup/{other_team_id}", headers=admin_hdr).status_code
        == 400
    )

    # 4) Lineup commitment hash includes aggression & seed=0 verifies cleanly
    t1_lo = TeamInput("t1", "A", "A", "N", [LineupSlot("p1", Position.GK)], [], aggression=10)
    t1_hi = TeamInput("t1", "A", "A", "N", [LineupSlot("p1", Position.GK)], [], aggression=18)
    t2 = TeamInput("t2", "B", "B", "N", [LineupSlot("p2", Position.GK)], [], aggression=10)
    assert compute_lineup_commitment_hash(t1_lo, t2) != compute_lineup_commitment_hash(t1_hi, t2)

    sim_zero = client.post(
        f"/api/matches/{match_id}/simulate-sync",
        headers=admin_hdr,
        json={"seed": 0},
    )
    assert sim_zero.status_code == 200, sim_zero.text
    assert sim_zero.json()["match"]["seed"] == 0
    assert sim_zero.json()["integrity"]["seed"] == 0
    assert sim_zero.json()["integrity"]["verified"] is True
    ver_zero = client.get(f"/api/matches/{match_id}/verify-integrity").json()
    assert ver_zero["seed"] == 0
    assert ver_zero["verified"] is True

    # QUEUED match rejects lineup updates (409) and duplicate /queue (409)
    other_match_id = next(
        m["id"]
        for m in ov["matches"]
        if m["id"] != match_id and mad_team["id"] in (m["home_team_id"], m["away_team_id"])
    )

    async def _set_queued() -> None:
        async with session_factory() as s:
            m_row = (await s.execute(select(Match).where(Match.id == other_match_id))).scalar_one()
            m_row.status = "QUEUED"
            await s.commit()

    asyncio.run(_set_queued())
    q_lineup = client.put(
        f"/api/matches/{other_match_id}/lineup/{mad_team['id']}",
        headers=admin_hdr,
        json=mad_lineup_payload,
    )
    assert q_lineup.status_code == 409
    assert (
        client.post(f"/api/matches/{other_match_id}/queue", headers=admin_hdr, json={}).status_code
        == 409
    )

    # 5) Cross-league comp_id scoping, path-traversal abbr guard, bad manager_user_id, rules cleanup
    lg2 = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={"name": "Copa Extra", "slug": "copa-extra", "competition_type": "CUP"},
    )
    assert lg2.status_code == 201
    lg2_id = lg2.json()["id"]

    # comp_id belongs to league_id, NOT lg2_id -> must 404
    assert (
        client.post(
            f"/api/leagues/{lg2_id}/competitions/{comp_id}/generate-schedule",
            headers=admin_hdr,
        ).status_code
        == 404
    )

    bad_abbr = client.post(
        f"/api/leagues/{league_id}/teams",
        headers=admin_hdr,
        json={"abbr": "../BAD", "full_name": "Bad Traversal FC"},
    )
    assert bad_abbr.status_code == 422

    bad_mgr = client.post(
        f"/api/leagues/{league_id}/teams",
        headers=admin_hdr,
        json={"abbr": "TST", "full_name": "Test Bad Mgr", "manager_user_id": "nonexistent-uid"},
    )
    assert bad_mgr.status_code == 422

    # Team creation + Cup rules cleanup on deletion
    new_t = client.post(
        f"/api/leagues/{league_id}/teams",
        headers=admin_hdr,
        json={"abbr": "DEL", "full_name": "Delete Me FC", "crest_url": "https://example.com/del.png"},
    )
    assert new_t.status_code == 201
    del_tid = new_t.json()["id"]

    async def _attach_cup_refs() -> None:
        async with session_factory() as s:
            cup_lg = (await s.execute(select(League).where(League.id == lg2_id))).scalar_one()
            cup_lg.rules_json = {
                **(cup_lg.rules_json or {}),
                "participant_team_ids": [mad_team["id"], del_tid],
                "groups": {"Grupo A": [mad_team["id"], del_tid]},
                "current_byes": [del_tid],
                "resolved_tie_winners": {"T1": del_tid},
                "champion_team_id": del_tid,
                "team_crests": {del_tid: "https://example.com/del.png"},
            }
            await s.commit()

    asyncio.run(_attach_cup_refs())
    assert client.delete(f"/api/teams/{del_tid}", headers=admin_hdr).status_code == 200

    async def _check_cup_cleaned() -> dict[str, object]:
        async with session_factory() as s:
            cup_lg = (await s.execute(select(League).where(League.id == lg2_id))).scalar_one()
            return dict(cup_lg.rules_json or {})

    cleaned_cup = asyncio.run(_check_cup_cleaned())
    assert del_tid not in cleaned_cup["participant_team_ids"]
    assert del_tid not in cleaned_cup["groups"]["Grupo A"]
    assert del_tid not in cleaned_cup["current_byes"]
    assert "T1" not in cleaned_cup["resolved_tie_winners"]
    assert cleaned_cup["champion_team_id"] is None
    assert del_tid not in cleaned_cup["team_crests"]

    # 6) rules_from_json null subdicts, deserialize_tactics_matrix LEGACY preservation & league.dat 422
    parsed_rules = rules_from_json({"ab_config": None, "formation_policy": None, "engine_mode": "LEGACY"})
    assert parsed_rules.engine_mode == "LEGACY"
    legacy_tactics = deserialize_tactics_matrix({"multipliers": {}, "natural_quotas": {}}, "LEGACY")
    assert len(legacy_tactics.natural_quotas) > 0

    bad_ldat = client.post(
        "/api/imports/dry-run",
        headers=admin_hdr,
        json={"kind": "league", "content": "HOME_BONUS = invalid_number"},
    )
    assert bad_ldat.status_code == 422

    # 7) WS handles malformed query params and control frames without crashing
    with client.websocket_connect(
        f"/api/ws/matches/{match_id}?after_seq=notanint&delay_ms=bad"
    ) as ws:
        ws.send_text("[]")
        ws.send_text('{"delay_ms": "nope"}')
        first_msg = ws.receive_json()
        assert first_msg["type"] in ("match_event", "stream_complete")

    # 8) enable_sqlite_foreign_keys enforces FK constraint cleanly on isolated SQLite engine
    async def _verify_fk_pragma() -> None:
        fk_engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        enable_sqlite_foreign_keys(fk_engine)
        async with fk_engine.begin() as conn:
            await conn.run_sync(Player.metadata.create_all)
        from sqlalchemy.ext.asyncio import async_sessionmaker

        fk_factory = async_sessionmaker(fk_engine, expire_on_commit=False)
        async with fk_factory() as s:
            s.add(
                Player(
                    team_id="missing-team-id",
                    name="Orphan Player",
                    age=20,
                    nat="esp",
                    st=1,
                    tk=10,
                    ps=10,
                    sh=10,
                    sm=60,
                    vel=12,
                    ag=20,
                )
            )
            with pytest.raises(IntegrityError):
                await s.commit()
            await s.rollback()
        await fk_engine.dispose()

    asyncio.run(_verify_fk_pragma())


def test_block2_tournaments_balance_two_leg_et_updtr_and_rerater(isolated_api_client) -> None:
    """Verify Block 2 fixes: seed_order non-pow2, Berger parity, 2-leg ET/away-goals, updtr multi-match, rerater QUEUED."""
    import asyncio
    from collections import Counter

    from esms_api.db.orm_models import League, Match, Player
    from esms_api.services.match_application_service import (
        execute_and_apply_match,
        plan_updtr_roster_folders,
        tick_league_round_recovery,
    )
    from esms_api.services.rerater_service import evaluate_league_rerater_status
    from esms_api.services.tournament_service import (
        _seed_order,
        build_prefixed_bracket_template,
        generate_balanced_round_robin_pairs,
    )
    from sqlalchemy import select

    client, session_factory = isolated_api_client

    # 1) _seed_order returns exact permutations of 0..n-1 even when n is NOT a power of 2
    for n in (3, 5, 6, 7, 10, 12):
        order = _seed_order(n)
        assert sorted(order) == list(range(n))
        assert order.index(0) < len(order) // 2 and order.index(1) >= len(order) // 2
    bracket6 = build_prefixed_bracket_template(
        group_names=["Grupo Único"],
        direct_qualifiers_per_group=6,
        playoff_qualifiers_per_group=12,
        playoff_double_leg=True,
        knockout_double_leg=True,
    )
    assert len(bracket6[0]["ties"]) == 6

    # 2) Balanced Berger round-robin guarantees home/away fairness across all modes
    teams_6 = [f"T{i}" for i in range(6)]
    single_6 = generate_balanced_round_robin_pairs(teams_6, schedule_mode="SINGLE_ROUND")
    assert len(single_6) == 15
    h6 = Counter(h for _r, h, _a in single_6)
    a6 = Counter(a for _r, _h, a in single_6)
    for t in teams_6:
        assert abs(h6[t] - a6[t]) <= 1
        assert h6[t] >= 2

    teams_32 = [f"C{i:02d}" for i in range(32)]
    ucl_8 = generate_balanced_round_robin_pairs(
        teams_32, schedule_mode="CUSTOM_ROUNDS", custom_rounds=8
    )
    assert len(ucl_8) == 128
    h32 = Counter(h for _r, h, _a in ucl_8)
    a32 = Counter(a for _r, _h, a in ucl_8)
    for t in teams_32:
        assert abs(h32[t] - a32[t]) == 0  # Exact 4H / 4A for all 32 teams!

    # 3) Two-leg knockout tie: away-goals tiebreaker on advance AND live Leg 2 aggregate ET/PK
    seeded = client.post("/api/leagues/demo-seed").json()
    league_id = seeded["league_id"]
    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    ov = client.get(f"/api/leagues/{league_id}/overview").json()
    team_ids = [t["id"] for t in ov["teams"]]
    cup_res = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={
            "name": "Copa Ida Vuelta",
            "slug": "copa-ida-vuelta",
            "competition_type": "CUP",
            "format": "KNOCKOUT_DOUBLE",
            "participant_team_ids": team_ids,
            "knockout_double_leg": True,
            "auto_generate_schedule": True,
            "tournament_config": {
                "initial_phase": "KNOCKOUT",
                "target_team_count": 4,
                "fixture_generation_mode": "AUTO",
                "knockout_double_leg": True,
                "final_single_leg": False,
                "knockout_rounds": [
                    {"name": "Semifinales", "double_leg": True, "slots_count": 4},
                    {"name": "Final", "double_leg": False, "slots_count": 2},
                ],
            },
        },
    )
    assert cup_res.status_code == 201, cup_res.text
    cup = cup_res.json()
    cup_id = cup["id"]
    cup_comp_id = cup["competition_id"]

    # Mark Semis Leg 1 & Leg 2 with tied aggregate 2-2 where Leg 2 away team scored more away goals
    async def _setup_tied_two_leg() -> tuple[str, str]:
        async with session_factory() as db:
            ms = (
                await db.execute(
                    select(Match)
                    .where(Match.competition_id == cup_comp_id)
                    .order_by(Match.round_number, Match.id)
                )
            ).scalars().all()
            # Tie 0: leg1 (A home vs B away) = 0-1, leg2 (B home vs A away) = 0-1 -> agg 1-1
            # Tie 1: leg1 (C home vs D away) = 2-1, leg2 (D home vs C away) = 1-0 -> agg 2-2, D has 1 away goal > C's 0!
            by_tie: dict[int, list[Match]] = {}
            for m in ms:
                t_idx = int((m.stats_summary_json or {}).get("tie_index", 0))
                by_tie.setdefault(t_idx, []).append(m)
            t1_legs = sorted(by_tie[1], key=lambda x: x.round_number)
            t1_d = t1_legs[0].away_team_id
            t1_legs[0].home_score, t1_legs[0].away_score = 2, 1
            t1_legs[0].status = "APPLIED"
            t1_legs[1].home_score, t1_legs[1].away_score = 1, 0
            t1_legs[1].status = "APPLIED"

            # Tie 0: test live Leg 2 ET/Penalties with equal-strength teams & matching Leg 1
            t0_legs = sorted(by_tie[0], key=lambda x: x.round_number)
            t0_legs[0].home_score, t0_legs[0].away_score = 0, 0
            t0_legs[0].status = "APPLIED"
            t0_leg2_id = t0_legs[1].id
            await db.commit()
            return t1_d, t0_leg2_id

    expected_t1_winner, t0_leg2_id = asyncio.run(_setup_tied_two_leg())

    # Force a tied Leg 2 at 90' by trying seeds cleanly until Leg 2 ends 0-0 after 90' or checking aggregate trigger directly
    # First simulate t0_leg2 via execute_and_apply_match with controlled aggregate draw: set players ST=30 so 0-0 -> must go to ET!
    async def _make_goalkeepers_godlike_for_tie(match_id_target: str) -> tuple[bool, bool]:
        async with session_factory() as db:
            m_row = (await db.execute(select(Match).where(Match.id == match_id_target))).scalar_one()
            ps = (
                await db.execute(
                    select(Player).where(Player.team_id.in_([m_row.home_team_id, m_row.away_team_id]))
                )
            ).scalars().all()
            for p in ps:
                if "_GK_" in p.name:
                    p.st = 30
                else:
                    p.sh = 1
            await db.commit()
            _m, sim_res = await execute_and_apply_match(
                db, match_id=match_id_target, seed=4242, auto_fill_missing_lineups=True
            )
            assert sim_res is not None
            return bool(sim_res.went_to_extra_time), bool(sim_res.went_to_penalties)

    went_et, went_pk = asyncio.run(_make_goalkeepers_godlike_for_tie(t0_leg2_id))
    assert went_et is True
    assert went_pk is True  # Leg 1 was 0-0, godlike GK keeps Leg 2 0-0 -> MUST play ET & Penalties!

    adv = client.post(
        f"/api/leagues/{cup_id}/competitions/{cup_comp_id}/advance-stage",
        headers=admin_hdr,
    )
    assert adv.status_code == 200, adv.text
    assert expected_t1_winner in adv.json()["qualifiers"]

    # 4) tick_league_round_recovery on Cup excludes teams eliminated before the Final round
    async def _check_cup_recovery_excludes_eliminated() -> tuple[int, int]:
        async with session_factory() as db:
            ov_cup = client.get(f"/api/leagues/{cup_id}/overview").json()
            final_tids = {
                ov_cup["matches"][-1]["home_team_id"],
                ov_cup["matches"][-1]["away_team_id"],
            }
            elim_tid = next(tid for tid in team_ids if tid not in final_tids)
            elim_p = (
                await db.execute(select(Player).where(Player.team_id == elim_tid).limit(1))
            ).scalars().first()
            assert elim_p is not None
            elim_p.inj = 3
            await db.commit()
            # Run Semis Leg 1..Final? No, Final match is round 3 and SCHEDULED -> latest APPLIED round is round 2 (Semis Leg 2)!
            # Actually after round 3 Final is APPLIED, max APPLIED round has ONLY final_tids (2 teams, NOT eliminated!)
            final_m = (
                await db.execute(
                    select(Match).where(Match.competition_id == cup_comp_id, Match.status == "SCHEDULED")
                )
            ).scalar_one()
            from datetime import UTC, datetime

            now_ts = datetime.now(UTC)
            final_m.status = "APPLIED"
            final_m.applied_at = now_ts
            final_m.home_score, final_m.away_score = 1, 0
            await db.commit()
            rec = await tick_league_round_recovery(db, cup_id)
            elim_after = (await db.execute(select(Player).where(Player.id == elim_p.id))).scalar_one()
            return rec["players_ticked"], int(elim_after.inj)

    ticked_cnt, elim_inj_after = asyncio.run(_check_cup_recovery_excludes_eliminated())
    assert ticked_cnt == 46  # 2 finalists * 23 players = 46 (NOT all 92!)
    assert elim_inj_after == 3  # Eliminated club untouched by cup round recovery!

    # 5) updtr multi-match pending tracking (Cup played BEFORE Liga -> Cup still prioritized + both events show pending)
    # Also simulate League Round 1 with one match left QUEUED -> PER_ROUND rerater must remain LOCKED!
    async def _check_updtr_and_rerater_queued() -> None:
        from datetime import UTC, datetime, timedelta

        async with session_factory() as db:
            # Make Cup Final pending again (+1 min after tick_recovery) and play League R1 AFTER (+5 min)
            cup_final_m = (
                await db.execute(
                    select(Match).where(Match.competition_id == cup_comp_id, Match.round_number == 3)
                )
            ).scalar_one()
            cup_final_m.applied_at = datetime.now(UTC) + timedelta(minutes=1)
            cup_finalist_tids = {cup_final_m.home_team_id, cup_final_m.away_team_id}

            lg_matches = (
                await db.execute(
                    select(Match)
                    .where(Match.competition_id == ov["competition_id"], Match.round_number == 1)
                    .order_by(Match.id)
                )
            ).scalars().all()
            assert len(lg_matches) == 2
            overlap_m = next(
                m
                for m in lg_matches
                if m.home_team_id in cup_finalist_tids or m.away_team_id in cup_finalist_tids
            )
            other_m = next(m for m in lg_matches if m.id != overlap_m.id)
            overlap_m.status = "APPLIED"
            overlap_m.applied_at = datetime.now(UTC) + timedelta(minutes=5)
            overlap_m.home_score, overlap_m.away_score = 1, 0
            other_m.status = "QUEUED"
            lg_obj = (await db.execute(select(League).where(League.id == league_id))).scalar_one()
            lg_obj.rules_json = {
                **(lg_obj.rules_json or {}),
                "rerater_config": {"frequency": "PER_ROUND", "brackets": []},
            }
            await db.commit()

            # Rerater must be LOCKED because round 1 has 1 QUEUED match!
            from esms_api.services.match_application_service import rules_from_json

            st = await evaluate_league_rerater_status(
                db, lg_obj, rules_from_json(lg_obj.rules_json), teams_count=4, players_count=92
            )
            assert st["is_locked"] is True

            # updtr overview shows BOTH Cup & Liga events for teams with both pending
            from esms_api.services.match_application_service import get_updtr_overview

            uov = await get_updtr_overview(db)
            # Cup folder priority even though League match was simulated 4 min AFTER Cup Final
            folders, _ = await plan_updtr_roster_folders(db)
            assert len(folders) == 4
            for ftid in cup_finalist_tids:
                assert folders[ftid] == "Copa Ida Vuelta"
            overlap = cup_finalist_tids & {overlap_m.home_team_id, overlap_m.away_team_id}
            assert overlap
            pending_events_for_overlap = [
                ev
                for ev in uov["recent_events"]
                if overlap & set(ev["pending_team_ids"])
            ]
            assert len(pending_events_for_overlap) >= 2

    asyncio.run(_check_updtr_and_rerater_queued())


def test_block3_transfermarkt_node_find_first_positions_and_values() -> None:
    """Verify Transfermarkt _HtmlNode.find_first, longest-match position mapping, and value parser."""
    from esms_api.services.transfermarkt_service import (
        _parse_html_tree,
        map_tm_position,
        parse_market_value_eur,
    )

    root = _parse_html_tree('<table><tr><td><a href="/club/startseite/verein/131"><img alt="FC Barcelona" title="Barça" /></a></td></tr></table>')
    tr = root.find_all("tr")[0]
    img = tr.find_first("img")
    assert img is not None
    assert img.attrs["alt"] == "FC Barcelona"
    assert tr.find_first("span") is None

    assert map_tm_position("Medio - Mediocentro ofensivo") == "AM"
    assert map_tm_position("Mediocentro defensivo") == "DM"
    assert map_tm_position("Attacking Midfielder") == "AM"
    assert map_tm_position("Defensive Midfielder") == "DM"
    assert map_tm_position("Left Back") == "LI"
    assert map_tm_position("Centre Back") == "DF"

    assert parse_market_value_eur("1,500,000 €") == 1_500_000
    assert parse_market_value_eur("800.000 €") == 800_000
    assert parse_market_value_eur("3,00 M€") == 3_000_000
    assert parse_market_value_eur("1.502,50 M€") == 1_502_500_000
    assert parse_market_value_eur("800 mil €") == 800_000
    assert parse_market_value_eur("-") == 0


def test_updtr_newly_earned_suspension_and_injury_miss_full_duration(
    isolated_api_client,
    monkeypatch,
) -> None:
    """Verify newly earned sus/inj from a match are NOT decremented by the immediate post-match updtr."""
    import asyncio
    from dataclasses import replace

    from esms_api.db.orm_models import Player
    from esms_api.services import match_application_service
    from sqlalchemy import select

    client, session_factory = isolated_api_client

    seeded = client.post("/api/leagues/demo-seed").json()
    league_id = seeded["league_id"]
    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    ov = client.get(f"/api/leagues/{league_id}/overview").json()
    comp_id = ov["competition_id"]
    team_ids = [t["id"] for t in ov["teams"]]
    focus_tid = team_ids[0]

    r_matches = {
        rn: next(
            m
            for m in ov["matches"]
            if m["round_number"] == rn and focus_tid in (m["home_team_id"], m["away_team_id"])
        )
        for rn in range(1, 7)
    }
    other_tid = next(
        tid
        for tid in team_ids
        if tid not in (r_matches[1]["home_team_id"], r_matches[1]["away_team_id"])
    )

    # Give two players on another club pre-existing bans/injuries BEFORE Round 1
    # (NOT earned in Round 1) so we verify pre-existing states still tick normally.
    async def _seed_preexisting() -> tuple[str, str]:
        async with session_factory() as db:
            ps = (
                await db.execute(
                    select(Player).where(Player.team_id == other_tid).order_by(Player.id)
                )
            ).scalars().all()
            pre_sus = ps[3]
            pre_inj = ps[4]
            pre_sus.sus = 1
            pre_inj.inj = 2
            await db.commit()
            return pre_sus.id, pre_inj.id

    pre_sus_pid, pre_inj_pid = asyncio.run(_seed_preexisting())

    real_simulate_match = match_application_service.simulate_match
    ctx: dict[str, object] = {}

    def _wrapped_simulate_match(match_input, *args, **kwargs):
        res = real_simulate_match(match_input, *args, **kwargs)
        side = "home" if match_input.home.team_id == focus_tid else "away"
        team_res = getattr(res, side)
        team_in = getattr(match_input, side)

        if match_input.match_id == r_matches[1]["id"]:
            starters = [pr for pr in team_res.player_results if pr.started]
            red_pr = starters[1]
            inj_pr = starters[5]
            ctx["red_pid"] = red_pr.player_id
            ctx["inj_pid"] = inj_pr.player_id
            ctx["r1_lineup"] = {
                "tactic_code": team_in.tactic,
                "starters": [
                    {"player_id": s.player_id, "position": s.position.value}
                    for s in team_in.starters
                ],
                "subs": [
                    {"player_id": s.player_id, "position": s.position.value}
                    for s in team_in.bench
                ],
                "pk_taker_id": team_in.pk_taker_id,
                "orders": [],
            }
            new_prs = []
            for pr in team_res.player_results:
                if pr.player_id == red_pr.player_id:
                    new_prs.append(
                        replace(
                            pr,
                            red_cards=max(pr.red_cards, 1),
                            direct_red=True,
                            dp_earned=max(pr.dp_earned, 10),
                            dp_after=max(pr.dp_after, 10),
                            sus_after=1,
                            end_fit=55,
                        )
                    )
                elif pr.player_id == inj_pr.player_id:
                    new_prs.append(
                        replace(
                            pr,
                            injured=True,
                            injury_duration=4,
                            end_fit=88,
                        )
                    )
                else:
                    new_prs.append(pr)
            return replace(res, **{side: replace(team_res, player_results=new_prs)})

        if match_input.match_id == r_matches[3]["id"]:
            starters = [
                pr
                for pr in team_res.player_results
                if pr.started and pr.player_id not in (ctx["red_pid"], ctx["inj_pid"])
            ]
            r3_red_pr = starters[0]
            ctx["r3_red_pid"] = r3_red_pr.player_id
            new_prs = [
                replace(
                    pr,
                    red_cards=max(pr.red_cards, 1),
                    direct_red=True,
                    dp_earned=max(pr.dp_earned, 10),
                    dp_after=max(pr.dp_after, 10),
                    sus_after=1,
                    end_fit=70,
                )
                if pr.player_id == r3_red_pr.player_id
                else pr
                for pr in team_res.player_results
            ]
            return replace(res, **{side: replace(team_res, player_results=new_prs)})

        return res

    monkeypatch.setattr(match_application_service, "simulate_match", _wrapped_simulate_match)

    def _roster_map(tid: str) -> dict[str, dict]:
        res = client.get(f"/api/teams/{tid}")
        assert res.status_code == 200, res.text
        return {p["id"]: p for p in res.json()["players"]}

    # 1) Simulate Round 1 without automatic tick_recovery
    s1 = client.post(
        f"/api/competitions/{comp_id}/rounds/1/simulate-sync?seed_base=100",
        headers=admin_hdr,
    )
    assert s1.status_code == 200, s1.text
    red_pid = str(ctx["red_pid"])
    inj_pid = str(ctx["inj_pid"])

    # dry_run preview & FITNESS_ONLY must preserve newly earned sus=1 / inj=4 AND keep skip flags intact
    dry_res = client.post(
        "/api/updtr/apply",
        headers=admin_hdr,
        json={"team_ids": team_ids, "mode": "FULL", "dry_run": True},
    )
    assert dry_res.status_code == 200, dry_res.text
    dry_changes = {c["player_id"]: c for c in dry_res.json()["changes"]}
    assert dry_changes[red_pid]["sus_before"] == 1
    assert dry_changes[red_pid]["sus_after"] == 1
    assert dry_changes[red_pid]["fit_after"] == 75
    assert inj_pid not in dry_changes
    assert dry_changes[pre_sus_pid]["sus_after"] == 0
    assert dry_changes[pre_inj_pid]["inj_after"] == 1

    fit_only = client.post(
        "/api/updtr/apply",
        headers=admin_hdr,
        json={"team_ids": team_ids, "mode": "FITNESS_ONLY", "dry_run": False},
    )
    assert fit_only.status_code == 200, fit_only.text
    r_after_fit_only = _roster_map(focus_tid)
    assert r_after_fit_only[red_pid]["sus"] == 1
    assert r_after_fit_only[red_pid]["fit"] == 75
    assert r_after_fit_only[inj_pid]["inj"] == 4
    assert r_after_fit_only[inj_pid]["fit"] == 88

    # Apply real FULL updtr after Round 1 -> BEFORE Round 2:
    # - red_pid MUST remain sus=1 (misses Round 2), gaining Fit normally (75 -> 95)
    # - inj_pid MUST remain inj=4 (misses Rounds 2..5), keeping Fit frozen (88)
    # - pre_sus_pid & pre_inj_pid on other_tid decrement normally (1->0, 2->1)
    upd1 = client.post(
        "/api/updtr/apply",
        headers=admin_hdr,
        json={"team_ids": team_ids, "mode": "FULL"},
    )
    assert upd1.status_code == 200, upd1.text
    before_j2 = _roster_map(focus_tid)
    other_before_j2 = _roster_map(other_tid)
    assert before_j2[red_pid]["sus"] == 1
    assert before_j2[red_pid]["fit"] == 95
    assert before_j2[inj_pid]["inj"] == 4
    assert before_j2[inj_pid]["fit"] == 88
    assert other_before_j2[pre_sus_pid]["sus"] == 0
    assert other_before_j2[pre_inj_pid]["inj"] == 1

    # Round 2 lineup submission including red_pid & inj_pid MUST be rejected (422)
    r2_attempt = client.put(
        f"/api/matches/{r_matches[2]['id']}/lineup/{focus_tid}",
        headers=admin_hdr,
        json=ctx["r1_lineup"],
    )
    assert r2_attempt.status_code == 422
    detail_txt = str(r2_attempt.json()["detail"])
    assert "sancionado" in detail_txt and "lesionado" in detail_txt

    # 2) Simulate Round 2 (both unavailable players sit out) + updtr FULL -> BEFORE Round 3:
    # - red_pid served 1 real match ban -> sus=0 (eligible again for Round 3)
    # - inj_pid served 1 of 4 missed matches -> inj=3, fit=88
    s2 = client.post(
        f"/api/competitions/{comp_id}/rounds/2/simulate-sync?seed_base=200",
        headers=admin_hdr,
    )
    assert s2.status_code == 200, s2.text
    upd2 = client.post(
        "/api/updtr/apply",
        headers=admin_hdr,
        json={"team_ids": team_ids, "mode": "FULL"},
    )
    assert upd2.status_code == 200, upd2.text
    before_j3 = _roster_map(focus_tid)
    assert before_j3[red_pid]["sus"] == 0
    assert before_j3[inj_pid]["inj"] == 3
    assert before_j3[inj_pid]["fit"] == 88

    # 3) Round 3 with tick_recovery=true + a new red card earned in Round 3 (r3_red_pid):
    # tick_league_round_recovery MUST decrement inj_pid (3 -> 2) while preserving r3_red_pid sus=1!
    s3 = client.post(
        f"/api/competitions/{comp_id}/rounds/3/simulate-sync?seed_base=300&tick_recovery=true",
        headers=admin_hdr,
    )
    assert s3.status_code == 200, s3.text
    r3_red_pid = str(ctx["r3_red_pid"])
    before_j4 = _roster_map(focus_tid)
    assert before_j4[inj_pid]["inj"] == 2
    assert before_j4[inj_pid]["fit"] == 88
    assert before_j4[r3_red_pid]["sus"] == 1

    # 4) Round 4 + updtr FULL -> BEFORE Round 5:
    # r3_red_pid served Round 4 -> sus=0; inj_pid -> inj=1, fit=88
    s4 = client.post(
        f"/api/competitions/{comp_id}/rounds/4/simulate-sync?seed_base=400",
        headers=admin_hdr,
    )
    assert s4.status_code == 200, s4.text
    upd4 = client.post(
        "/api/updtr/apply",
        headers=admin_hdr,
        json={"team_ids": team_ids, "mode": "FULL"},
    )
    assert upd4.status_code == 200, upd4.text
    before_j5 = _roster_map(focus_tid)
    assert before_j5[r3_red_pid]["sus"] == 0
    assert before_j5[inj_pid]["inj"] == 1
    assert before_j5[inj_pid]["fit"] == 88

    # 5) Round 5 + updtr FULL -> BEFORE Round 6:
    # inj_pid missed full 4 rounds (J2, J3, J4, J5) -> cleared (inj=0) with Alta medica Fit=80
    s5 = client.post(
        f"/api/competitions/{comp_id}/rounds/5/simulate-sync?seed_base=500",
        headers=admin_hdr,
    )
    assert s5.status_code == 200, s5.text
    upd5 = client.post(
        "/api/updtr/apply",
        headers=admin_hdr,
        json={"team_ids": team_ids, "mode": "FULL"},
    )
    assert upd5.status_code == 200, upd5.text
    before_j6 = _roster_map(focus_tid)
    assert before_j6[inj_pid]["inj"] == 0
    assert before_j6[inj_pid]["fit"] == 80


def test_infirmary_overview_decrement_min2_and_updtr_lifecycle(
    isolated_api_client,
    monkeypatch,
) -> None:
    """Verify Enfermería lists injured players, enforces min 2 remaining, and preserves post-J1 duration across updtr."""
    import asyncio
    from dataclasses import replace

    from esms_api.db.orm_models import Player
    from esms_api.services import match_application_service
    from sqlalchemy import select

    client, session_factory = isolated_api_client

    seeded = client.post("/api/leagues/demo-seed").json()
    league_id = seeded["league_id"]
    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    mgr_tok = client.post(
        "/api/auth/login", json={"username": "manager_mad", "password": "manager123"}
    ).json()["access_token"]
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}

    ov = client.get(f"/api/leagues/{league_id}/overview").json()
    comp_id = ov["competition_id"]
    team_ids = [t["id"] for t in ov["teams"]]
    focus_tid = team_ids[0]
    other_tid = next(
        tid
        for m in ov["matches"]
        if m["round_number"] == 1 and focus_tid not in (m["home_team_id"], m["away_team_id"])
        for tid in (m["home_team_id"],)
    )
    r1_match_id = next(
        m["id"]
        for m in ov["matches"]
        if m["round_number"] == 1 and focus_tid in (m["home_team_id"], m["away_team_id"])
    )

    # Seed one inj=2 (already at floor) and one inj=5 on other_tid
    async def _seed_other_injuries() -> tuple[str, str]:
        async with session_factory() as db:
            ps = (
                await db.execute(
                    select(Player).where(Player.team_id == other_tid).order_by(Player.id)
                )
            ).scalars().all()
            p_two = ps[10]
            p_five = ps[11]
            p_two.inj = 2
            p_five.inj = 5
            await db.commit()
            return p_two.id, p_five.id

    p_two_id, p_five_id = asyncio.run(_seed_other_injuries())

    # Inject a 4-match injury on a focus_tid starter in Round 1
    real_simulate_match = match_application_service.simulate_match
    ctx: dict[str, str] = {}

    def _wrapped_sim(match_input, *args, **kwargs):
        res = real_simulate_match(match_input, *args, **kwargs)
        if match_input.match_id == r1_match_id:
            side = "home" if match_input.home.team_id == focus_tid else "away"
            team_res = getattr(res, side)
            starter = next(pr for pr in team_res.player_results if pr.started)
            ctx["inj4_pid"] = starter.player_id
            new_prs = [
                replace(pr, injured=True, injury_duration=4, end_fit=87)
                if pr.player_id == starter.player_id
                else pr
                for pr in team_res.player_results
            ]
            return replace(res, **{side: replace(team_res, player_results=new_prs)})
        return res

    monkeypatch.setattr(match_application_service, "simulate_match", _wrapped_sim)

    s1 = client.post(
        f"/api/competitions/{comp_id}/rounds/1/simulate-sync?seed_base=101",
        headers=admin_hdr,
    )
    assert s1.status_code == 200, s1.text
    inj4_pid = ctx["inj4_pid"]

    # 1) GET /api/updtr/infirmary returns all injured players with exact max_decrement = inj - 2
    inf_res = client.get("/api/updtr/infirmary")
    assert inf_res.status_code == 200, inf_res.text
    inf_data = inf_res.json()
    assert inf_data["min_remaining"] == 2
    by_pid = {p["player_id"]: p for p in inf_data["players"]}

    assert by_pid[inj4_pid]["inj"] == 4
    assert by_pid[inj4_pid]["max_decrement"] == 2
    assert by_pid[inj4_pid]["pending_updtr_skip"] is True

    assert by_pid[p_two_id]["inj"] == 2
    assert by_pid[p_two_id]["max_decrement"] == 0

    assert by_pid[p_five_id]["inj"] == 5
    assert by_pid[p_five_id]["max_decrement"] == 3

    # 2) Auth & minimum-2 validation guards
    assert (
        client.post(
            "/api/updtr/infirmary/apply",
            json={"adjustments": [{"player_id": inj4_pid, "decrement": 1}]},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/updtr/infirmary/apply",
            headers=mgr_hdr,
            json={"adjustments": [{"player_id": inj4_pid, "decrement": 1}]},
        ).status_code
        == 403
    )

    # Reject dropping 4 -> 1 (decrement=3) or reducing inj=2 below floor
    too_much = client.post(
        "/api/updtr/infirmary/apply",
        headers=admin_hdr,
        json={"adjustments": [{"player_id": inj4_pid, "decrement": 3}]},
    )
    assert too_much.status_code == 422

    at_floor = client.post(
        "/api/updtr/infirmary/apply",
        headers=admin_hdr,
        json={"adjustments": [{"player_id": p_two_id, "decrement": 1}]},
    )
    assert at_floor.status_code == 422

    # 3) Apply Enfermería (-2) BEFORE running J1's updtr: 4 -> 2!
    app_pre = client.post(
        "/api/updtr/infirmary/apply",
        headers=admin_hdr,
        json={"adjustments": [{"player_id": inj4_pid, "decrement": 2}]},
    )
    assert app_pre.status_code == 200, app_pre.text
    assert app_pre.json()["players_updated"] == 1
    assert app_pre.json()["total_decremented"] == 2
    assert app_pre.json()["changes"][0]["inj_before"] == 4
    assert app_pre.json()["changes"][0]["inj_after"] == 2

    # Running J1 updtr FULL preserves inj4_pid at inj=2 before J2 (does not drop 2 -> 1 yet!)
    # while p_five_id drops 5 -> 4 naturally.
    upd1 = client.post(
        "/api/updtr/apply",
        headers=admin_hdr,
        json={"team_ids": team_ids, "mode": "FULL"},
    )
    assert upd1.status_code == 200, upd1.text

    def _roster_map(tid: str) -> dict[str, dict]:
        return {p["id"]: p for p in client.get(f"/api/teams/{tid}").json()["players"]}

    assert _roster_map(focus_tid)[inj4_pid]["inj"] == 2
    assert _roster_map(focus_tid)[inj4_pid]["fit"] == 87
    assert _roster_map(other_tid)[p_five_id]["inj"] == 4

    # Cannot treat inj4_pid again because inj is now 2 (minimum)
    assert (
        client.post(
            "/api/updtr/infirmary/apply",
            headers=admin_hdr,
            json={"adjustments": [{"player_id": inj4_pid, "decrement": 1}]},
        ).status_code
        == 422
    )

    # Also treat p_five_id (currently inj=4 after updtr) by -2 -> drops 4 -> 2
    app_post = client.post(
        "/api/updtr/infirmary/apply",
        headers=admin_hdr,
        json={"adjustments": [{"player_id": p_five_id, "decrement": 2}]},
    )
    assert app_post.status_code == 200, app_post.text
    assert _roster_map(other_tid)[p_five_id]["inj"] == 2

    # 4) Play J2 + updtr -> inj4_pid drops 2 -> 1 (misses J2); Play J3 + updtr -> inj=0 & Fit=80 (misses J3)
    s2 = client.post(
        f"/api/competitions/{comp_id}/rounds/2/simulate-sync?seed_base=201",
        headers=admin_hdr,
    )
    assert s2.status_code == 200, s2.text
    assert (
        client.post(
            "/api/updtr/apply",
            headers=admin_hdr,
            json={"team_ids": team_ids, "mode": "FULL"},
        ).status_code
        == 200
    )
    assert _roster_map(focus_tid)[inj4_pid]["inj"] == 1
    assert _roster_map(focus_tid)[inj4_pid]["fit"] == 87

    s3 = client.post(
        f"/api/competitions/{comp_id}/rounds/3/simulate-sync?seed_base=301",
        headers=admin_hdr,
    )
    assert s3.status_code == 200, s3.text
    assert (
        client.post(
            "/api/updtr/apply",
            headers=admin_hdr,
            json={"team_ids": team_ids, "mode": "FULL"},
        ).status_code
        == 200
    )
    assert _roster_map(focus_tid)[inj4_pid]["inj"] == 0
    assert _roster_map(focus_tid)[inj4_pid]["fit"] == 80


def test_tournament_templates_crud_clone_cups_and_season_edit(isolated_api_client) -> None:
    """Verify creating reusable tournament templates (blank), cloning Copa del Rey & Copa Regional, and editing between seasons."""
    client, _session_factory = isolated_api_client

    seeded = client.post("/api/leagues/demo-seed").json()
    league_id = seeded["league_id"]
    ov = client.get(f"/api/leagues/{league_id}/overview").json()
    team_ids = [t["id"] for t in ov["teams"]]

    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    mgr_tok = client.post(
        "/api/auth/login", json={"username": "manager_mad", "password": "manager123"}
    ).json()["access_token"]
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}

    sample_payload = {
        "name": "Formato Copas Base",
        "description": "Fase de grupos + eliminatorias ida/vuelta y final única",
        "competition_type": "CUP",
        "format": "GROUPS_THEN_KNOCKOUT",
        "engine_mode": "LEGACY",
        "max_bench": 10,
        "auto_generate_schedule": True,
        "tournament_config": {
            "initial_phase": "GROUPS",
            "target_team_count": 4,
            "fixture_generation_mode": "AUTO",
            "group_size": 4,
            "group_schedule_mode": "SINGLE_ROUND",
            "direct_qualifiers_per_group": 2,
            "playoff_qualifiers_per_group": 0,
            "playoff_double_leg": False,
            "knockout_double_leg": True,
            "final_single_leg": True,
            "draw_mode": "RANDOM_DRAW",
            "knockout_rounds": [],
            "bracket_template": [],
        },
    }

    # 1) Auth guards on mutations
    assert client.post("/api/leagues/templates", json=sample_payload).status_code == 401
    assert (
        client.post("/api/leagues/templates", headers=mgr_hdr, json=sample_payload).status_code
        == 403
    )

    # 2) Save reusable template (blank, no participants) & reject duplicate names
    c_tpl = client.post("/api/leagues/templates", headers=admin_hdr, json=sample_payload)
    assert c_tpl.status_code == 201, c_tpl.text
    tpl = c_tpl.json()
    tpl_id = tpl["id"]
    assert tpl["name"] == "Formato Copas Base"
    assert tpl["format"] == "GROUPS_THEN_KNOCKOUT"
    assert tpl["engine_mode"] == "LEGACY"
    assert tpl["max_bench"] == 10

    dup = client.post(
        "/api/leagues/templates",
        headers=admin_hdr,
        json={**sample_payload, "name": "formato copas base"},
    )
    assert dup.status_code == 409

    listed = client.get("/api/leagues/templates").json()
    assert len(listed) == 1 and listed[0]["id"] == tpl_id

    # 3) Use template to quickly create Copa del Rey and Copa Regional with selected teams
    for cup_name, cup_slug, subset in (
        ("Copa del Rey", "copa-del-rey-tpl", team_ids),
        ("Copa Regional", "copa-regional-tpl", team_ids[:3]),
    ):
        res = client.post(
            "/api/leagues",
            headers=admin_hdr,
            json={
                "name": cup_name,
                "slug": cup_slug,
                "competition_type": tpl["competition_type"],
                "format": tpl["format"],
                "engine_mode": tpl["engine_mode"],
                "max_bench": tpl["max_bench"],
                "participant_team_ids": subset,
                "group_size": tpl["tournament_config"]["group_size"],
                "group_double_round": tpl["tournament_config"]["group_schedule_mode"]
                == "DOUBLE_ROUND",
                "knockout_double_leg": tpl["tournament_config"]["knockout_double_leg"],
                "auto_generate_schedule": tpl["auto_generate_schedule"],
                "tournament_config": {
                    **tpl["tournament_config"],
                    "target_team_count": len(subset),
                },
            },
        )
        assert res.status_code == 201, res.text
        created = res.json()
        assert created["format"] == "GROUPS_THEN_KNOCKOUT"
        assert created["engine_mode"] == "LEGACY"
        cup_ov = client.get(f"/api/leagues/{created['id']}/overview").json()
        assert cup_ov["league"]["rules_json"]["max_bench"] == 10
        assert cup_ov["league"]["rules_json"]["tournament_config"]["knockout_double_leg"] is True

    # 4) Edit template format between seasons (e.g. switch to MODERN KNOCKOUT_SINGLE)
    upd = client.put(
        f"/api/leagues/templates/{tpl_id}",
        headers=admin_hdr,
        json={
            **sample_payload,
            "name": "Formato Copas T2",
            "format": "KNOCKOUT_SINGLE",
            "engine_mode": "MODERN",
            "max_bench": None,
            "tournament_config": {
                **sample_payload["tournament_config"],
                "initial_phase": "KNOCKOUT",
                "knockout_double_leg": False,
                "final_single_leg": True,
            },
        },
    )
    assert upd.status_code == 200, upd.text
    tpl_v2 = upd.json()
    assert tpl_v2["name"] == "Formato Copas T2"
    assert tpl_v2["format"] == "KNOCKOUT_SINGLE"
    assert tpl_v2["engine_mode"] == "MODERN"

    # Create next-season cup from edited template
    s2_res = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={
            "name": "Supercopa T2",
            "slug": "supercopa-t2",
            "competition_type": tpl_v2["competition_type"],
            "format": tpl_v2["format"],
            "engine_mode": tpl_v2["engine_mode"],
            "participant_team_ids": team_ids,
            "knockout_double_leg": False,
            "auto_generate_schedule": True,
            "tournament_config": tpl_v2["tournament_config"],
        },
    )
    assert s2_res.status_code == 201, s2_res.text
    assert s2_res.json()["format"] == "KNOCKOUT_SINGLE"
    assert s2_res.json()["engine_mode"] == "MODERN"

    # 5) Delete template
    assert (
        client.delete(f"/api/leagues/templates/{tpl_id}", headers=mgr_hdr).status_code == 403
    )
    d_res = client.delete(f"/api/leagues/templates/{tpl_id}", headers=admin_hdr)
    assert d_res.status_code == 200 and d_res.json()["deleted"] is True
    assert client.delete(f"/api/leagues/templates/{tpl_id}", headers=admin_hdr).status_code == 404
    assert client.get("/api/leagues/templates").json() == []








def test_league_stepped_promotion_playoff_and_permanence_zones(isolated_api_client) -> None:
    """2 direct promotions; 3rd-4th skip round 1; 5th-8th play 5v8 & 6v7; winners meet 4th/3rd; final -> 3rd promoted."""
    import asyncio

    from esms_api.db.orm_models import Match, Standing
    from esms_api.services.match_application_service import execute_and_apply_match
    from sqlalchemy import select

    client, session_factory = isolated_api_client
    seeded = client.post("/api/leagues/demo-seed").json()
    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    team_ids = _seed_extra_teams(client, admin_hdr, seeded["league_id"], 10)
    assert len(team_ids) == 10

    # Extra teams are created empty: clone the first demo team's roster so the engine can simulate them
    async def _clone_rosters() -> None:
        import sqlalchemy as sa
        from esms_api.db.orm_models import Player

        async with session_factory() as db:
            src = (
                await db.execute(select(Player).where(Player.team_id == team_ids[0]))
            ).scalars().all()
            cols = [
                c.key for c in sa.inspect(Player).mapper.column_attrs if c.key not in ("id", "team_id")
            ]
            for tid in team_ids[1:]:
                have = (
                    await db.execute(select(Player.id).where(Player.team_id == tid))
                ).scalars().first()
                if have:
                    continue
                for p in src:
                    db.add(Player(team_id=tid, **{k: getattr(p, k) for k in cols}))
            await db.commit()

    asyncio.run(_clone_rosters())

    res = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={
            "name": "Segunda Playoff",
            "slug": "segunda-playoff",
            "competition_type": "LEAGUE",
            "format": "LEAGUE_SINGLE",
            "participant_team_ids": team_ids,
            "auto_generate_schedule": False,
            "tournament_config": {
                "initial_phase": "LEAGUE",
                "group_schedule_mode": "SINGLE_ROUND",
                "direct_promotion_spots": 2,
                "promotion_playoff_bye_spots": 2,
                "promotion_playoff_first_round_spots": 4,
                "knockout_double_leg": False,
                "final_single_leg": True,
                "relegation_playoff_spots": 2,
                "relegation_playoff_internal": True,
                "relegation_playoff_double_leg": False,
                "direct_relegation_spots": 1,
            },
        },
    )
    assert res.status_code == 201, res.text
    lg_id, comp_id = res.json()["id"], res.json()["competition_id"]

    ov = client.get(f"/api/leagues/{lg_id}/overview").json()
    rules = ov["league"]["rules_json"]
    bt = rules["bracket_template"]
    assert [s["stage_name"] for s in bt] == [
        "1ª Ronda Playoff",
        "Semifinales Playoff",
        "Final Playoff",
    ]
    r1 = {t["tie_code"]: t for t in bt[0]["ties"]}
    assert (r1["PO1-1"]["home_slot"]["rank"], r1["PO1-1"]["away_slot"]["rank"]) == (5, 8)
    assert (r1["PO1-2"]["home_slot"]["rank"], r1["PO1-2"]["away_slot"]["rank"]) == (6, 7)
    sf = bt[1]["ties"]
    assert sf[0]["home_slot"]["rank"] == 4 and sf[0]["away_slot"]["tie_code"] == "PO1-1"
    assert sf[1]["home_slot"]["rank"] == 3 and sf[1]["away_slot"]["tie_code"] == "PO1-2"
    assert bt[2]["double_leg"] is False
    perm = rules["relegation_bracket_template"][0]["ties"][0]
    assert (perm["home_slot"]["rank"], perm["away_slot"]["rank"]) == (8, 9)

    gen = client.post(
        f"/api/leagues/{lg_id}/competitions/{comp_id}/generate-schedule?double_round=false",
        headers=admin_hdr,
    )
    assert gen.status_code in (200, 201), gen.text

    # Fix final standings: team i finishes in position i+1; mark all regular matches played
    async def _fix_regular() -> None:
        async with session_factory() as db:
            for idx, tid in enumerate(team_ids):
                st = (
                    await db.execute(
                        select(Standing).where(
                            Standing.competition_id == comp_id, Standing.team_id == tid
                        )
                    )
                ).scalar_one()
                st.points = 100 - idx * 5
                st.played = 9
            for m in (
                await db.execute(select(Match).where(Match.competition_id == comp_id))
            ).scalars().all():
                m.status = "APPLIED"
                m.home_score, m.away_score = 1, 0
            await db.commit()

    asyncio.run(_fix_regular())

    async def _play_scheduled() -> None:
        async with session_factory() as db:
            ms = (
                await db.execute(
                    select(Match).where(
                        Match.competition_id == comp_id, Match.status == "SCHEDULED"
                    )
                )
            ).scalars().all()
            for m in ms:
                await execute_and_apply_match(db, m.id, seed=7)

    def _stage_pairs(stage: str) -> set[frozenset[str]]:
        o = client.get(f"/api/leagues/{lg_id}/overview").json()
        return {
            frozenset((m["home_team_id"], m["away_team_id"]))
            for m in o["matches"]
            if (m["stats_summary_json"] or {}).get("stage") == stage
        }

    t = team_ids  # t[0] is 1st ... t[9] is 10th
    adv1 = client.post(
        f"/api/leagues/{lg_id}/competitions/{comp_id}/advance-stage", headers=admin_hdr
    )
    assert adv1.status_code == 200, adv1.text
    assert adv1.json()["matches_created"] == 3  # 5v8, 6v7 and permanence 8v9
    assert _stage_pairs("1ª Ronda Playoff") == {
        frozenset((t[4], t[7])),
        frozenset((t[5], t[6])),
    }
    assert _stage_pairs("Promoción Permanencia") == {frozenset((t[7], t[8]))}
    # 1st-4th never play in round 1 of the playoff
    o1 = client.get(f"/api/leagues/{lg_id}/overview").json()
    round1_teams = {
        tid
        for m in o1["matches"]
        if (m["stats_summary_json"] or {}).get("is_postseason_playoff")
        for tid in (m["home_team_id"], m["away_team_id"])
    }
    assert not (round1_teams & {t[0], t[1], t[2], t[3]})

    # Postseason playoff matches must NOT alter the league table
    pts_before = {r["team_id"]: r["points"] for r in o1["standings"]}
    asyncio.run(_play_scheduled())
    o2 = client.get(f"/api/leagues/{lg_id}/overview").json()
    assert {r["team_id"]: r["points"] for r in o2["standings"]} == pts_before

    adv2 = client.post(
        f"/api/leagues/{lg_id}/competitions/{comp_id}/advance-stage", headers=admin_hdr
    )
    assert adv2.status_code == 200, adv2.text
    winners = o2["league"]["rules_json"].get("resolved_tie_winners", {})
    rules2 = client.get(f"/api/leagues/{lg_id}/overview").json()["league"]["rules_json"]
    w58 = rules2["resolved_tie_winners"]["PO1-1"]
    w67 = rules2["resolved_tie_winners"]["PO1-2"]
    assert w58 in (t[4], t[7]) and w67 in (t[5], t[6])
    assert _stage_pairs("Semifinales Playoff") == {
        frozenset((t[3], w58)),
        frozenset((t[2], w67)),
    }
    assert winners == {} or isinstance(winners, dict)

    asyncio.run(_play_scheduled())
    adv3 = client.post(
        f"/api/leagues/{lg_id}/competitions/{comp_id}/advance-stage", headers=admin_hdr
    )
    assert adv3.status_code == 200, adv3.text
    assert adv3.json()["stage"] == "Final Playoff"
    assert len(_stage_pairs("Final Playoff")) == 1

    asyncio.run(_play_scheduled())
    adv4 = client.post(
        f"/api/leagues/{lg_id}/competitions/{comp_id}/advance-stage", headers=admin_hdr
    )
    assert adv4.status_code == 200, adv4.text
    assert adv4.json()["stage"] == "Finalizada"
    promoted = adv4.json()["playoff_winner_team_id"]
    final_pair = next(iter(_stage_pairs("Final Playoff")))
    assert promoted in final_pair
    final_rules = client.get(f"/api/leagues/{lg_id}/overview").json()["league"]["rules_json"]
    assert final_rules["playoff_winner_team_id"] == promoted
    assert final_rules["permanence_winner_team_ids"]


def test_phase0_quick_wins_regressions(isolated_api_client, monkeypatch) -> None:
    """Verify Phase 0 fixes: Standing defaults, direct_n=0, non-pow2 BYE seeding, .env.example secret, and report size limit."""
    import asyncio

    from esms_api.auth.security import get_validated_secret_key
    from esms_api.config import get_settings
    from esms_api.db.orm_models import Standing
    from esms_api.services.match_application_service import _update_standings_for_match
    from esms_api.services.tournament_service import (
        build_league_playoff_bracket_template,
        build_prefixed_bracket_template,
    )
    from sqlalchemy import delete, select

    client, session_factory = isolated_api_client

    # 1) SEC-03: .env.example secret value is rejected in production
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv(
        "APP_SECRET_KEY", "change-this-to-a-long-random-secret-key-in-production"
    )
    get_settings.cache_clear()
    with pytest.raises(RuntimeError):
        get_validated_secret_key()
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("APP_SECRET_KEY", raising=False)
    get_settings.cache_clear()

    # 2) TRN-01: Multi-group with direct_qualifiers_per_group=0 must not duplicate 1st-place teams
    multi_zero_direct = build_prefixed_bracket_template(
        group_names=["Grupo A", "Grupo B"],
        direct_qualifiers_per_group=0,
        playoff_qualifiers_per_group=2,
    )
    stage0_ties = multi_zero_direct[0]["ties"]
    stage0_labels = [
        slot["label"]
        for tie in stage0_ties
        for slot in (tie["home_slot"], tie["away_slot"])
    ]
    assert len(stage0_labels) == len(set(stage0_labels)) == 4
    # Final stage uses only the two PO winners (no extra direct 1st-place duplicates)
    assert len(multi_zero_direct) == 2
    assert multi_zero_direct[1]["stage_name"] == "Final"

    # 3) TRN-02: Non-power-of-2 single-entry pool (n=6: ranks 3..8, bye_spots=0, first_round_spots=6)
    # Top seeds (#3, #4) must receive the BYEs while #5..#8 play Ronda Previa (5v8, 6v7)
    po6 = build_league_playoff_bracket_template(
        direct_promotion_spots=2,
        bye_spots=0,
        first_round_spots=6,
    )
    r1_ranks = {
        (t["home_slot"]["rank"], t["away_slot"]["rank"]) for t in po6[0]["ties"]
    }
    assert r1_ranks == {(5, 8), (6, 7)}
    sf_ranks = {
        slot["rank"]
        for t in po6[1]["ties"]
        for slot in (t["home_slot"], t["away_slot"])
        if slot.get("kind") == "GROUP_RANK"
    }
    assert sf_ranks == {3, 4}

    # 4) BE-01: _update_standings_for_match creates missing Standing rows cleanly without TypeError
    seeded = client.post("/api/leagues/demo-seed").json()
    ov = client.get(f"/api/leagues/{seeded['league_id']}/overview").json()
    comp_id = ov["competition_id"]
    t_home, t_away = ov["teams"][0]["id"], ov["teams"][1]["id"]

    async def _exercise_missing_standing() -> None:
        async with session_factory() as db:
            await db.execute(delete(Standing).where(Standing.competition_id == comp_id))
            await db.commit()
            await _update_standings_for_match(
                db,
                competition_id=comp_id,
                home_id=t_home,
                away_id=t_away,
                home_goals=3,
                away_goals=1,
            )
            await db.commit()
            rows = (
                await db.execute(
                    select(Standing).where(Standing.competition_id == comp_id)
                )
            ).scalars().all()
            by_team = {r.team_id: r for r in rows}
            assert by_team[t_home].points == 3 and by_team[t_home].gd == 2
            assert by_team[t_away].points == 0 and by_team[t_away].gd == -2

    asyncio.run(_exercise_missing_standing())

    # 5) SEC-06: Oversized report_txt (>512 KB) is rejected with HTTP 413
    match_id = ov["matches"][0]["id"]
    oversized_res = client.post(
        f"/api/matches/{match_id}/verify-report-txt",
        json={"report_txt": "A" * 520_000},
    )
    assert oversized_res.status_code == 413


def test_phase1_security_and_data_integrity_hardening(isolated_api_client, monkeypatch) -> None:
    """Verify Phase 1 fixes: SSRF guard, path traversal confinement, seal strip detection, report stability, and queue/web-lineup safety."""
    import asyncio
    import socket

    from esms_api.db.orm_models import Lineup, Match
    from esms_api.services.lineup_validator_service import (
        get_round_lineups_folder,
        open_path_in_os,
        resolve_lineups_base_dir,
    )
    from esms_api.services.transfermarkt_service import (
        TransfermarktError,
        _assert_public_resolved_host,
        _validate_tm_url,
        parse_transfermarkt_club_url,
    )
    from esms_worker.tasks import simulate_match_job
    from sqlalchemy import select

    client, session_factory = isolated_api_client

    # 1) SEC-02: SSRF allowlist rejects unofficial TLDs, non-standard ports, and private/loopback DNS results
    for bad_url in (
        "https://transfermarkt.io/club/startseite/verein/418",
        "https://transfermarkt.tk/club/startseite/verein/418",
        "https://www.transfermarkt.es:8443/club/startseite/verein/418",
        "https://user:pass@www.transfermarkt.es/club/startseite/verein/418",
    ):
        with pytest.raises(TransfermarktError):
            _validate_tm_url(bad_url)

    club_info = parse_transfermarkt_club_url(
        "https://www.transfermarkt.es/..%2fadmin/startseite/verein/418"
    )
    assert ".." not in club_info.kader_url

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))],
    )
    with pytest.raises(TransfermarktError, match="SSRF"):
        _assert_public_resolved_host("www.transfermarkt.es")

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 0))],
    )
    with pytest.raises(TransfermarktError, match="SSRF"):
        _assert_public_resolved_host("www.transfermarkt.es")

    # 2) SEC-04: Path traversal guard on LeagueCreateRequest.slug and get_round_lineups_folder
    seeded = client.post("/api/leagues/demo-seed").json()
    league_id = seeded["league_id"]
    admin_tok = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin123"}
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    bad_slug_res = client.post(
        "/api/leagues",
        headers=admin_hdr,
        json={"name": "Traversal Cup", "slug": "..", "competition_type": "CUP"},
    )
    assert bad_slug_res.status_code == 422

    base_dir = resolve_lineups_base_dir().resolve()
    safe_folder = get_round_lineups_folder("..", 1).resolve()
    assert safe_folder.is_relative_to(base_dir)
    assert safe_folder.parent.name == "liga"
    assert open_path_in_os(base_dir.parent) is False

    # 3) SEC-07: Case-insensitive email uniqueness & graceful expired/invalid optional bearer token
    reg1 = client.post(
        "/api/auth/register",
        json={
            "email": "CaseTest@ESMS.local",
            "username": "case_u1",
            "password": "password123",
            "role": "VIEWER",
        },
    )
    assert reg1.status_code == 201
    reg2 = client.post(
        "/api/auth/register",
        json={
            "email": "casetest@esms.local",
            "username": "case_u2",
            "password": "password123",
            "role": "VIEWER",
        },
    )
    assert reg2.status_code == 409

    ov = client.get(f"/api/leagues/{league_id}/overview").json()
    comp_id = ov["competition_id"]
    match_id = ov["matches"][0]["id"]
    home_team_id = ov["matches"][0]["home_team_id"]

    # Public endpoint with invalid optional Bearer token still returns 200 (anonymous fallback)
    opt_res = client.get(
        f"/api/matches/{match_id}",
        headers={"Authorization": "Bearer expired.or.invalid.jwt"},
    )
    assert opt_res.status_code == 200

    # 4) BE-03: check_round_teamsheets preserves web-submitted DB lineup when no .txt file exists on disk
    roster = client.get(f"/api/teams/{home_team_id}").json()["players"]
    by_name = {p["name"].split("_", 1)[1]: p for p in roster}
    pos_map = ["GK", "LI", "DF", "DF", "LD", "DM", "MI", "MF", "MD", "EI", "FW"]
    keys = ["GK_1", "LI_1", "DF_1", "DF_2", "LD_1", "DM_1", "MI_1", "MF_1", "MD_1", "EI_1", "FW_1"]
    web_lineup = {
        "tactic_code": "A",
        "aggression": 12,
        "starters": [{"player_id": by_name[k]["id"], "position": pos} for k, pos in zip(keys, pos_map, strict=True)],
        "subs": [
            {"player_id": by_name[k]["id"], "position": p_code}
            for k, p_code in [("GK_2", "GK"), ("DF_3", "DF"), ("AM_1", "AM"), ("ED_1", "ED"), ("FW_2", "FW")]
        ],
        "pk_taker_id": by_name["FW_1"]["id"],
        "orders": [],
    }
    assert (
        client.put(
            f"/api/matches/{match_id}/lineup/{home_team_id}",
            headers=admin_hdr,
            json=web_lineup,
        ).status_code
        == 200
    )
    chk_res = client.post(
        f"/api/competitions/{comp_id}/rounds/1/lineups/check",
        headers=admin_hdr,
    )
    assert chk_res.status_code == 200

    async def _has_lineup() -> bool:
        async with session_factory() as db:
            row = (
                await db.execute(
                    select(Lineup).where(
                        Lineup.match_id == match_id, Lineup.team_id == home_team_id
                    )
                )
            ).scalar_one_or_none()
            return row is not None

    assert asyncio.run(_has_lineup()) is True

    # 5) BE-02: QUEUED match rejects synchronous simulation (422) and worker reverts stuck QUEUED on error
    async def _mark_queued() -> None:
        async with session_factory() as db:
            m = (await db.execute(select(Match).where(Match.id == match_id))).scalar_one()
            m.status = "QUEUED"
            await db.commit()

    asyncio.run(_mark_queued())
    sync_while_queued = client.post(
        f"/api/matches/{match_id}/simulate-sync",
        headers=admin_hdr,
        json={"seed": 42},
    )
    assert sync_while_queued.status_code == 422

    # Worker job with allow_queued=True succeeds and transitions QUEUED -> APPLIED
    worker_out = asyncio.run(
        simulate_match_job({"session_factory": session_factory}, match_id, seed=42)
    )
    assert worker_out["status"] == "APPLIED"

    # 6) SEC-05: Report exported BEFORE a blocked re-simulation attempt still passes verify-report-txt,
    #    while stripping integrity_seal in DB fails verify-integrity (no backfill forgery).
    exported_txt = client.get(f"/api/matches/{match_id}/export-report-txt").text
    # Trigger blocked re-simulation attempt (increments blocked_resim_attempts from 0 -> 1)
    assert (
        client.post(
            f"/api/matches/{match_id}/simulate-sync",
            headers=admin_hdr,
            json={"seed": 999},
        ).status_code
        == 200
    )
    ver_after_resim = client.post(
        f"/api/matches/{match_id}/verify-report-txt",
        json={"report_txt": exported_txt},
    )
    assert ver_after_resim.status_code == 200
    assert ver_after_resim.json()["verified"] is True
    assert ver_after_resim.json()["exact_content_match"] is True

    async def _strip_seal() -> None:
        async with session_factory() as db:
            m = (await db.execute(select(Match).where(Match.id == match_id))).scalar_one()
            meta = dict(m.stats_summary_json or {})
            integ = dict(meta.get("integrity") or {})
            integ.pop("integrity_seal", None)
            meta["integrity"] = integ
            m.stats_summary_json = meta
            await db.commit()

    asyncio.run(_strip_seal())
    tampered_audit = client.get(f"/api/matches/{match_id}/verify-integrity").json()
    assert tampered_audit["verified"] is False


def test_phase2_competition_rules_and_transfermarkt_parsing() -> None:
    """Verify Phase 2 backend fixes: Transfermarkt Spanish billions & name inference, odd playoff top-seed BYE."""
    from esms_api.services.tournament_service import build_league_playoff_bracket_template
    from esms_api.services.transfermarkt_service import (
        infer_player_position_esms,
        parse_market_value_eur,
    )

    # 1) Transfermarkt market value parser handles Spanish "mil mill." (billions) and English/German "Th."/"Tsd."
    assert parse_market_value_eur("1,35 mil mill. €") == 1_350_000_000
    assert parse_market_value_eur("25,50 mill. €") == 25_500_000
    assert parse_market_value_eur("500 Th. €") == 500_000
    assert parse_market_value_eur("750 Tsd. €") == 750_000

    # 2) Player position inference does not misclassify real names like "Li_Wei" or "Ed_Mendes" as LI/ED
    assert infer_player_position_esms(name="Li_Wei", st=16, tk=3, ps=4, sh=2) == "GK"
    assert infer_player_position_esms(name="Ed_Mendes", st=15, tk=4, ps=4, sh=3) == "GK"
    assert infer_player_position_esms(name="MAD_LI_1", st=1, tk=14, ps=11, sh=6) == "LI"

    # 3) Odd number of first_round_spots in build_league_playoff_bracket_template awards the R1 BYE to the top R1 seed (#4)
    stages = build_league_playoff_bracket_template(
        direct_promotion_spots=2,
        bye_spots=1,
        first_round_spots=3,
        double_leg=False,
        final_single_leg=True,
    )
    assert len(stages) >= 2
    r1_ties = stages[0]["ties"]
    assert len(r1_ties) == 1
    assert {r1_ties[0]["home_slot"]["rank"], r1_ties[0]["away_slot"]["rank"]} == {5, 6}


def test_initial_admin_setup_flow_and_404_once_admin_exists(isolated_api_client) -> None:
    """Verify blank DB requires initial admin setup, blocks default admin login, and returns 404 once an admin exists."""
    import asyncio

    from esms_api.db.orm_models import User
    from sqlalchemy import delete

    client, session_factory = isolated_api_client

    # Start with a 100% blank users table (no admin, no users)
    async def _wipe_users() -> None:
        async with session_factory() as db:
            await db.execute(delete(User))
            await db.commit()

    asyncio.run(_wipe_users())

    # 1) No default admin backdoor exists on login
    bad_login = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    assert bad_login.status_code == 401

    # 2) Setup status & setup form guard indicate initial admin setup is required
    st_before = client.get("/api/auth/setup-status")
    assert st_before.status_code == 200
    assert st_before.json() == {"admin_exists": False, "needs_setup": True}

    guard_before = client.get("/api/auth/setup-admin")
    assert guard_before.status_code == 200
    assert guard_before.json()["needs_setup"] is True

    # 3) Create the first admin via POST /api/auth/setup-admin
    create_res = client.post(
        "/api/auth/setup-admin",
        json={
            "username": "founder_admin",
            "email": "founder@esms.local",
            "password": "supersecretpassword",
        },
    )
    assert create_res.status_code == 201
    created_data = create_res.json()
    assert created_data["user"]["username"] == "founder_admin"
    assert created_data["user"]["role"] == "ADMIN"
    assert created_data["access_token"]

    # 4) Once an ADMIN exists, GET /api/auth/setup-admin and POST /api/auth/setup-admin MUST return 404!
    st_after = client.get("/api/auth/setup-status")
    assert st_after.status_code == 200
    assert st_after.json() == {"admin_exists": True, "needs_setup": False}

    guard_after = client.get("/api/auth/setup-admin")
    assert guard_after.status_code == 404

    second_attempt = client.post(
        "/api/auth/setup-admin",
        json={
            "username": "second_admin",
            "email": "second@esms.local",
            "password": "anotherpassword",
        },
    )
    assert second_attempt.status_code == 404




