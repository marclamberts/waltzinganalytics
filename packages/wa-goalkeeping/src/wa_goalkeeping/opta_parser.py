"""Parse Opta Scoresway match JSONs into GK-centric modeling datasets."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

# Opta pitch is 100x100; standardizing to 105m x 68m for true geometric distances/angles
PITCH_LENGTH_M = 105.0
PITCH_WIDTH_M = 68.0
GOAL_Y = 50.0
GOAL_WIDTH_M = 7.32
GOAL_HALF_M = GOAL_WIDTH_M / 2.0


def _qmap(event: dict[str, Any]) -> dict[int, Any]:
    """Return {qualifierId: value} for an Opta event (True if valueless)."""
    out: dict[int, Any] = {}
    for q in event.get("qualifier", []):
        qid = q.get("qualifierId")
        if qid is not None:
            out[int(qid)] = q.get("value", True)
    return out


def _to_float(val: Any, default: float = np.nan) -> float:
    if val is None or val is True or val is False:
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _abs_sec(event: dict[str, Any]) -> float:
    """Monotonic match time in seconds (period 1: 0+, period 2: 2700+)."""
    p = int(event.get("periodId", 1))
    m = float(event.get("timeMin", 0))
    s = float(event.get("timeSec", 0))
    base = 0.0 if p == 1 else (45.0 * 60.0 if p == 2 else 90.0 * 60.0)
    # In period 2, Opta timeMin starts at 45, so subtract 45 if >=45 to avoid double count
    if p == 2 and m >= 45:
        return base + (m - 45.0) * 60.0 + s
    if p == 1:
        return m * 60.0 + s
    return m * 60.0 + s


def _shot_geometry(x: float, y: float) -> tuple[float, float]:
    """Return (distance_m, angle_rad) to goal center (x=100, y=50) on 105x68m pitch."""
    dx = max(0.0, (100.0 - x) / 100.0 * PITCH_LENGTH_M)
    dy = (y - GOAL_Y) / 100.0 * PITCH_WIDTH_M
    dist = math.hypot(dx, dy)
    # Visible goal angle between the two posts
    y_top = dy + GOAL_HALF_M
    y_bot = dy - GOAL_HALF_M
    if dx < 0.05:
        angle = math.pi if abs(dy) <= GOAL_HALF_M else 0.0
    else:
        angle = abs(math.atan2(y_top, dx) - math.atan2(y_bot, dx))
    return dist, angle


def _parse_lineups_and_gks(
    events: list[dict[str, Any]],
) -> tuple[
    dict[str, list[tuple[float, str, str]]],
    dict[str, str],
    set[str],
    float,
]:
    """Track active GK timeline per team, player names, GK set, and match duration."""
    # team_id -> list of (start_sec, gk_player_id, gk_player_name)
    gk_timeline: dict[str, list[tuple[float, str, str]]] = {}
    player_names: dict[str, str] = {}
    gk_ids: set[str] = set()
    team_ids: list[str] = []

    max_min = 90.0
    for e in events:
        t_min = float(e.get("timeMin", 0))
        if t_min > max_min and e.get("periodId") in (1, 2):
            max_min = t_min
        pid = e.get("playerId")
        pname = e.get("playerName")
        if pid and pname:
            player_names[pid] = pname

        if e.get("typeId") == 34:
            tid = str(e.get("contestantId"))
            if tid not in team_ids:
                team_ids.append(tid)
            qm = _qmap(e)
            pids = [x.strip() for x in str(qm.get(30, "")).split(",") if x.strip()]
            poss = [x.strip() for x in str(qm.get(44, "")).split(",") if x.strip()]
            statuses = [x.strip() for x in str(qm.get(131, "")).split(",") if x.strip()]
            for p_id, pos, st in zip(pids, poss, statuses):
                if pos == "1":
                    gk_ids.add(p_id)
                    # st != "0" means starter (1..11)
                    if st != "0":
                        gk_timeline.setdefault(tid, []).append((0.0, p_id, player_names.get(p_id, p_id)))

    # Handle GK substitutions (typeId 18 = Player Off, typeId 19 = Player On)
    for e in events:
        if e.get("typeId") == 19:
            pid = e.get("playerId")
            tid = str(e.get("contestantId"))
            if pid and (pid in gk_ids):
                t_sec = _abs_sec(e)
                gk_timeline.setdefault(tid, []).append((t_sec, pid, player_names.get(pid, pid)))

    # Fallback: if any GK event (10, 11, 41, 52, 54, 58, 59) has a player in gk_ids
    # and team has no starter, fill it
    for tid in gk_timeline:
        gk_timeline[tid].sort(key=lambda x: x[0])

    return gk_timeline, player_names, gk_ids, max_min


def _active_gk(
    gk_timeline: dict[str, list[tuple[float, str, str]]],
    team_id: str,
    t_sec: float,
) -> tuple[str | None, str | None]:
    tl = gk_timeline.get(team_id, [])
    if not tl:
        return None, None
    chosen = tl[0]
    for start_s, pid, pname in tl:
        if start_s <= t_sec + 1.0:
            chosen = (start_s, pid, pname)
        else:
            break
    return chosen[1], chosen[2]


@dataclass
class ParsedEredivisieData:
    shots: pd.DataFrame
    saves: pd.DataFrame
    oneonones: pd.DataFrame
    sweep_opps: pd.DataFrame
    crosses: pd.DataFrame
    gk_summary: pd.DataFrame


def parse_all_matches(data_dir: str | Path) -> ParsedEredivisieData:
    """Parse all Opta match JSONs in `data_dir` into modeling DataFrames."""
    files = sorted(Path(data_dir).glob("*.json"))
    if not files:
        raise FileNotFoundError(f"No .json files found in {data_dir}")

    shot_rows: list[dict[str, Any]] = []
    save_rows: list[dict[str, Any]] = []
    oneonone_rows: list[dict[str, Any]] = []
    sweep_rows: list[dict[str, Any]] = []
    cross_rows: list[dict[str, Any]] = []
    gk_match_stats: list[dict[str, Any]] = []

    for fpath in files:
        match_stem = fpath.stem
        match_date = match_stem[:10]
        raw = json.loads(fpath.read_text(encoding="utf-8"))
        events: list[dict[str, Any]] = raw.get("event", [])
        if not events:
            continue

        gk_timeline, player_names, gk_ids, max_min = _parse_lineups_and_gks(events)
        teams = list(gk_timeline.keys())
        if len(teams) != 2:
            # Fallback from events
            teams = list({str(e.get("contestantId")) for e in events if e.get("contestantId")})[:2]
        if len(teams) != 2:
            continue

        def _other_team(tid: str) -> str:
            return teams[1] if tid == teams[0] else teams[0]

        # Backfill player names from all events
        for e in events:
            pid = e.get("playerId")
            pname = e.get("playerName")
            if pid and pname and pid not in player_names:
                player_names[pid] = pname

        # Refresh timeline names
        for tid, tl in gk_timeline.items():
            gk_timeline[tid] = [(s, pid, player_names.get(pid, pid)) for s, pid, _ in tl]

        # Track GK minutes per match
        # Approximate total match minutes = max_min (typically 90-98)
        total_match_sec = max(90.0 * 60.0, max_min * 60.0)
        gk_mins: dict[tuple[str, str], dict[str, Any]] = {}
        for tid, tl in gk_timeline.items():
            for idx, (start_s, pid, pname) in enumerate(tl):
                end_s = tl[idx + 1][0] if idx + 1 < len(tl) else total_match_sec
                mins = max(0.0, (end_s - start_s) / 60.0)
                key = (pid, tid)
                if key not in gk_mins:
                    gk_mins[key] = {
                        "match_id": match_stem,
                        "match_date": match_date,
                        "gk_id": pid,
                        "gk_name": pname,
                        "team_id": tid,
                        "minutes": 0.0,
                        "passes_attempted": 0,
                        "passes_completed": 0,
                        "long_passes_attempted": 0,
                        "long_passes_completed": 0,
                        "recoveries": 0,
                        "clearances": 0,
                        "oob_def_actions": 0,
                        "goals_conceded": 0,
                    }
                gk_mins[key]["minutes"] += mins

        # Index events by eventId per team and build sequential list with abs_sec
        ev_by_id: dict[int, dict[str, Any]] = {}
        for idx, e in enumerate(events):
            e["_idx"] = idx
            e["_sec"] = _abs_sec(e)
            if e.get("eventId") is not None:
                ev_by_id[(str(e.get("contestantId")), int(e["eventId"]))] = e

        # Pre-index GK save events by (team_id, eventId) for fast linking via qualifier 233
        # Also track running score per team for match state
        score = {teams[0]: 0, teams[1]: 0}

        for idx, e in enumerate(events):
            tid_ev = e.get("typeId")
            team_id = str(e.get("contestantId"))
            if team_id not in teams:
                continue
            opp_team = _other_team(team_id)
            t_sec = e["_sec"]
            qm = _qmap(e)
            pid = e.get("playerId")
            is_gk_ev = pid in gk_ids

            # Update GK distribution & general defensive stats
            if is_gk_ev and (pid, team_id) in gk_mins:
                st = gk_mins[(pid, team_id)]
                if tid_ev == 1:
                    st["passes_attempted"] += 1
                    if e.get("outcome") == 1:
                        st["passes_completed"] += 1
                    plen = _to_float(qm.get(212), 0.0)
                    if plen >= 32.0 or (1 in qm):
                        st["long_passes_attempted"] += 1
                        if e.get("outcome") == 1:
                            st["long_passes_completed"] += 1
                elif tid_ev == 49:
                    st["recoveries"] += 1
                elif tid_ev == 12:
                    st["clearances"] += 1
                if tid_ev in (7, 8, 12, 49, 54, 59):
                    ex, ey = float(e.get("x", 0.0)), float(e.get("y", 50.0))
                    if ex > 16.5 or ey < 21.1 or ey > 78.9:
                        st["oob_def_actions"] += 1

            # Preceding event context (look back 1-2 events within 6s)
            prev_ev = events[idx - 1] if idx > 0 else None
            prev_same_team = (
                prev_ev is not None
                and str(prev_ev.get("contestantId")) == team_id
                and (t_sec - prev_ev["_sec"]) <= 6.0
            )
            prev_tid = prev_ev.get("typeId") if prev_same_team else -1
            prev_qm = _qmap(prev_ev) if prev_same_team else {}
            time_since_prev = (t_sec - prev_ev["_sec"]) if prev_same_team else 10.0

            # ------------------------------------------------------------------
            # 1 & 3. SHOTS ON TARGET (xSave) & 1v1s (x1v1)
            # ------------------------------------------------------------------
            is_unblocked_saved = tid_ev == 15 and (82 not in qm)
            is_non_og_goal = tid_ev == 16 and (28 not in qm)
            is_1v1_shot = (tid_ev in (13, 14, 15, 16)) and (89 in qm) and (28 not in qm)

            if is_unblocked_saved or is_non_og_goal or is_1v1_shot:
                gk_id, gk_name = _active_gk(gk_timeline, opp_team, t_sec)
                if is_non_og_goal and gk_id and (gk_id, opp_team) in gk_mins:
                    gk_mins[(gk_id, opp_team)]["goals_conceded"] += 1

                sx = float(e.get("x", 85.0))
                sy = float(e.get("y", 50.0))
                dist_m, angle_rad = _shot_geometry(sx, sy)
                gy = _to_float(qm.get(102), 50.0)
                gz = _to_float(qm.get(103), 15.0)
                # Distance from goal-mouth center (gy=50, gz=0..38 roughly in Opta)
                # Opta goal mouth: y in [45.2, 54.8] (posts), z in [0, 38] (crossbar ~38)
                gy_center_dist = abs(gy - 50.0)
                in_frame = int(45.0 <= gy <= 55.0 and 0.0 <= gz <= 40.0)

                body_part = "head" if 15 in qm else ("other" if 21 in qm else ("left" if 72 in qm else "right"))
                play_ctx = (
                    "penalty"
                    if 9 in qm
                    else (
                        "fast_break"
                        if 23 in qm
                        else (
                            "corner"
                            if 25 in qm
                            else ("free_kick" if 26 in qm else ("set_piece" if 24 in qm else "open_play"))
                        )
                    )
                )
                is_big_chance = int(214 in qm)
                is_1v1 = int(89 in qm)
                is_assisted = int(29 in qm)
                is_first_touch = int(328 in qm)
                is_volley = int(108 in qm or 109 in qm)
                is_following_corner = int(25 in qm)
                prev_was_through_ball = int(prev_tid == 1 and (4 in prev_qm))
                prev_was_cross = int(prev_tid == 1 and (2 in prev_qm))
                prev_was_rebound = int(
                    idx > 0
                    and (t_sec - events[idx - 1]["_sec"]) <= 5.0
                    and events[idx - 1].get("typeId") in (10, 14, 15, 41)
                )
                score_diff_att = score[team_id] - score[opp_team]

                row_common = {
                    "match_id": match_stem,
                    "match_date": match_date,
                    "event_id": e.get("id"),
                    "period_id": int(e.get("periodId", 1)),
                    "time_min": int(e.get("timeMin", 0)),
                    "t_sec": t_sec,
                    "att_team_id": team_id,
                    "def_team_id": opp_team,
                    "shooter_id": pid,
                    "shooter_name": player_names.get(pid, pid),
                    "gk_id": gk_id,
                    "gk_name": gk_name,
                    "x": sx,
                    "y": sy,
                    "dist_m": dist_m,
                    "angle_rad": angle_rad,
                    "goal_y": gy,
                    "goal_z": gz,
                    "gy_center_dist": gy_center_dist,
                    "in_frame": in_frame,
                    "body_part": body_part,
                    "play_ctx": play_ctx,
                    "is_big_chance": is_big_chance,
                    "is_1v1": is_1v1,
                    "is_assisted": is_assisted,
                    "is_first_touch": is_first_touch,
                    "is_volley": is_volley,
                    "prev_was_through_ball": prev_was_through_ball,
                    "prev_was_cross": prev_was_cross,
                    "prev_was_rebound": prev_was_rebound,
                    "time_since_prev": min(time_since_prev, 10.0),
                    "score_diff_att": score_diff_att,
                    "is_goal": int(tid_ev == 16),
                    "is_saved": int(tid_ev == 15),
                    "is_on_target": int(is_unblocked_saved or is_non_og_goal),
                }

                if is_unblocked_saved or is_non_og_goal:
                    shot_rows.append(row_common)

                if is_1v1_shot:
                    oneonone_rows.append({**row_common, "event_kind": "shot_1v1", "gk_won": int(tid_ev != 16)})

            # Update score after checking shot
            if tid_ev == 16:
                if 28 in qm:
                    score[opp_team] += 1
                    gk_id, _ = _active_gk(gk_timeline, team_id, t_sec)
                    if gk_id and (gk_id, team_id) in gk_mins:
                        gk_mins[(gk_id, team_id)]["goals_conceded"] += 1
                else:
                    score[team_id] += 1

            # ------------------------------------------------------------------
            # 2. GK SAVES -> REBOUND MODEL (xRebound)
            # ------------------------------------------------------------------
            if tid_ev == 10 and is_gk_ev:
                # Find linked shot via qualifier 233 (eventId on opposite team)
                linked_eid = _to_float(qm.get(233), -1)
                linked_shot = ev_by_id.get((opp_team, int(linked_eid))) if linked_eid > 0 else None
                shot_qm = _qmap(linked_shot) if linked_shot else {}
                if linked_shot:
                    sx = float(linked_shot.get("x", 85.0))
                    sy = float(linked_shot.get("y", 50.0))
                    gy = _to_float(shot_qm.get(102), 50.0)
                    gz = _to_float(shot_qm.get(103), 15.0)
                    body_part = (
                        "head"
                        if 15 in shot_qm
                        else ("other" if 21 in shot_qm else ("left" if 72 in shot_qm else "right"))
                    )
                    is_big_chance = int(214 in shot_qm)
                    is_1v1 = int(89 in shot_qm)
                    is_volley = int(108 in shot_qm or 109 in shot_qm)
                    is_free_kick = int(26 in shot_qm)
                else:
                    # Convert GK coords (own goal at x=0) to shot approx
                    sx = 100.0 - float(e.get("x", 10.0))
                    sy = 100.0 - float(e.get("y", 50.0))
                    gy, gz = 50.0, 15.0
                    body_part = "right"
                    is_big_chance = 0
                    is_1v1 = 0
                    is_volley = 0
                    is_free_kick = 0

                dist_m, angle_rad = _shot_geometry(sx, sy)
                is_caught_or_collected = int((176 in qm) or (177 in qm))
                is_parried_safe = int(173 in qm)
                is_parried_danger = int(174 in qm)
                is_diving = int(179 in qm)
                is_feet = int(183 in qm)

                # Look ahead 5 seconds for opponent shot or opponent touch/recovery
                opp_shot_within_5s = 0
                opp_touch_within_5s = 0
                for j in range(idx + 1, min(len(events), idx + 15)):
                    ne = events[j]
                    if ne["_sec"] - t_sec > 5.0:
                        break
                    if str(ne.get("contestantId")) == opp_team:
                        if ne.get("typeId") in (13, 14, 15, 16):
                            opp_shot_within_5s = 1
                            opp_touch_within_5s = 1
                            break
                        if ne.get("typeId") in (1, 3, 7, 49, 61):
                            opp_touch_within_5s = 1

                is_rebound_any = int(not is_caught_or_collected)
                is_danger_rebound = int(is_parried_danger == 1 or opp_shot_within_5s == 1)

                save_rows.append(
                    {
                        "match_id": match_stem,
                        "match_date": match_date,
                        "event_id": e.get("id"),
                        "t_sec": t_sec,
                        "gk_id": pid,
                        "gk_name": player_names.get(pid, pid),
                        "team_id": team_id,
                        "shot_x": sx,
                        "shot_y": sy,
                        "dist_m": dist_m,
                        "angle_rad": angle_rad,
                        "goal_y": gy,
                        "goal_z": gz,
                        "gy_center_dist": abs(gy - 50.0),
                        "body_part": body_part,
                        "is_big_chance": is_big_chance,
                        "is_1v1": is_1v1,
                        "is_volley": is_volley,
                        "is_free_kick": is_free_kick,
                        "is_diving": is_diving,
                        "is_feet": is_feet,
                        "is_caught_or_collected": is_caught_or_collected,
                        "is_parried_safe": is_parried_safe,
                        "is_parried_danger": is_parried_danger,
                        "opp_shot_within_5s": opp_shot_within_5s,
                        "opp_touch_within_5s": opp_touch_within_5s,
                        "is_rebound_any": is_rebound_any,
                        "is_danger_rebound": is_danger_rebound,
                    }
                )

            # ------------------------------------------------------------------
            # 3b. GK SMOTHER (typeId 54) -> counts in 1v1 & Sweeping
            # ------------------------------------------------------------------
            if tid_ev == 54 and is_gk_ev:
                gx, gy_ev = float(e.get("x", 8.0)), float(e.get("y", 50.0))
                # Convert GK defending coords to attacking coords for unified geometry
                sx = 100.0 - gx
                sy = 100.0 - gy_ev
                dist_m, angle_rad = _shot_geometry(sx, sy)
                oneonone_rows.append(
                    {
                        "match_id": match_stem,
                        "match_date": match_date,
                        "event_id": e.get("id"),
                        "period_id": int(e.get("periodId", 1)),
                        "time_min": int(e.get("timeMin", 0)),
                        "t_sec": t_sec,
                        "att_team_id": opp_team,
                        "def_team_id": team_id,
                        "shooter_id": None,
                        "shooter_name": None,
                        "gk_id": pid,
                        "gk_name": player_names.get(pid, pid),
                        "x": sx,
                        "y": sy,
                        "dist_m": dist_m,
                        "angle_rad": angle_rad,
                        "goal_y": 50.0,
                        "goal_z": 10.0,
                        "gy_center_dist": 0.0,
                        "in_frame": 1,
                        "body_part": "right",
                        "play_ctx": "open_play",
                        "is_big_chance": 1,
                        "is_1v1": 1,
                        "is_assisted": 1,
                        "is_first_touch": 0,
                        "is_volley": 0,
                        "prev_was_through_ball": 0,
                        "prev_was_cross": 0,
                        "prev_was_rebound": 0,
                        "time_since_prev": 2.0,
                        "score_diff_att": score[opp_team] - score[team_id],
                        "is_goal": 0,
                        "is_saved": 1,
                        "is_on_target": 1,
                        "event_kind": "smother",
                        "gk_won": 1,
                    }
                )

            # ------------------------------------------------------------------
            # 4. SWEEPING OPPORTUNITIES (xSweep)
            #    Opponent pass (typeId 1) that is NOT a cross/corner/FK and
            #    targets behind defense (x_end > 70) or is a through-ball (q4)
            # ------------------------------------------------------------------
            if tid_ev == 1 and (2 not in qm) and (5 not in qm) and (6 not in qm):
                px = float(e.get("x", 50.0))
                py = float(e.get("y", 50.0))
                ex_end = _to_float(qm.get(140), px)
                ey_end = _to_float(qm.get(141), py)
                is_tb = int(4 in qm)
                is_long = int((1 in qm) or _to_float(qm.get(212), 0.0) >= 32.0)

                if (ex_end >= 72.0 and (is_tb or is_long or px < 65.0)) or (is_tb and ex_end >= 65.0):
                    gk_id, gk_name = _active_gk(gk_timeline, opp_team, t_sec)
                    # Check next 5s for GK sweeper (59), smother (54), or out-of-box GK action
                    swept = 0
                    sweep_success = 0
                    sweep_type = "none"
                    for j in range(idx + 1, min(len(events), idx + 12)):
                        ne = events[j]
                        if ne["_sec"] - t_sec > 5.0:
                            break
                        if str(ne.get("contestantId")) == opp_team and ne.get("playerId") in gk_ids:
                            ntid = ne.get("typeId")
                            nx, ny = float(ne.get("x", 0.0)), float(ne.get("y", 50.0))
                            is_oob = nx > 16.5 or ny < 21.1 or ny > 78.9
                            if ntid in (59, 54) or (ntid in (7, 8, 12, 49) and is_oob):
                                swept = 1
                                sweep_success = int(ne.get("outcome", 1) == 1)
                                sweep_type = f"type_{ntid}"
                                break
                    pass_len = _to_float(qm.get(212), math.hypot((ex_end - px) * 1.05, (ey_end - py) * 0.68))
                    end_dist_goal, _ = _shot_geometry(ex_end, ey_end)
                    sweep_rows.append(
                        {
                            "match_id": match_stem,
                            "match_date": match_date,
                            "event_id": e.get("id"),
                            "t_sec": t_sec,
                            "att_team_id": team_id,
                            "def_team_id": opp_team,
                            "gk_id": gk_id,
                            "gk_name": gk_name,
                            "start_x": px,
                            "start_y": py,
                            "end_x": ex_end,
                            "end_y": ey_end,
                            "end_dist_goal": end_dist_goal,
                            "end_centrality": abs(ey_end - 50.0),
                            "pass_len": pass_len,
                            "is_through_ball": is_tb,
                            "is_long_ball": is_long,
                            "pass_completed": int(e.get("outcome", 0) == 1),
                            "score_diff_def": score[opp_team] - score[team_id],
                            "swept": swept,
                            "sweep_success": sweep_success,
                            "sweep_type": sweep_type,
                        }
                    )

            # ------------------------------------------------------------------
            # 5. BOX CROSSES -> CLAIMING MODEL (xClaim)
            #    Pass (typeId 1) with Cross (q2) entering penalty area (x_end >= 82, 20<=y_end<=80)
            # ------------------------------------------------------------------
            if tid_ev == 1 and (2 in qm):
                px = float(e.get("x", 75.0))
                py = float(e.get("y", 50.0))
                ex_end = _to_float(qm.get(140), 90.0)
                ey_end = _to_float(qm.get(141), 50.0)
                if ex_end >= 82.0 and 18.0 <= ey_end <= 82.0:
                    gk_id, gk_name = _active_gk(gk_timeline, opp_team, t_sec)
                    claimed = 0
                    claimed_clean = 0
                    punched = 0
                    punched_clean = 0
                    gk_intervened = 0
                    for j in range(idx + 1, min(len(events), idx + 10)):
                        ne = events[j]
                        if ne["_sec"] - t_sec > 4.0:
                            break
                        if str(ne.get("contestantId")) == opp_team and ne.get("playerId") in gk_ids:
                            ntid = ne.get("typeId")
                            if ntid == 11:
                                claimed = 1
                                claimed_clean = int(ne.get("outcome", 0) == 1)
                                gk_intervened = 1
                                break
                            if ntid == 41:
                                punched = 1
                                punched_clean = int(ne.get("outcome", 0) == 1)
                                gk_intervened = 1
                                break

                    end_dist_goal, _ = _shot_geometry(ex_end, ey_end)
                    cross_ctx = (
                        "corner"
                        if 5 in qm
                        else ("free_kick" if 6 in qm else "open_play")
                    )
                    swing = (
                        "inswinger"
                        if 195 in qm
                        else ("outswinger" if 196 in qm else ("straight" if 197 in qm else "other"))
                    )
                    cross_rows.append(
                        {
                            "match_id": match_stem,
                            "match_date": match_date,
                            "event_id": e.get("id"),
                            "t_sec": t_sec,
                            "att_team_id": team_id,
                            "def_team_id": opp_team,
                            "gk_id": gk_id,
                            "gk_name": gk_name,
                            "start_x": px,
                            "start_y": py,
                            "end_x": ex_end,
                            "end_y": ey_end,
                            "end_dist_goal": end_dist_goal,
                            "end_centrality": abs(ey_end - 50.0),
                            "cross_len": _to_float(qm.get(212), 25.0),
                            "cross_ctx": cross_ctx,
                            "swing": swing,
                            "is_high_cross": int(155 in qm or 156 in qm),
                            "score_diff_def": score[opp_team] - score[team_id],
                            "gk_intervened": gk_intervened,
                            "claimed": claimed,
                            "claimed_clean": claimed_clean,
                            "punched": punched,
                            "punched_clean": punched_clean,
                            "clean_box_control": int(claimed_clean == 1 or punched_clean == 1),
                        }
                    )

        gk_match_stats.extend(gk_mins.values())

    return ParsedEredivisieData(
        shots=pd.DataFrame(shot_rows),
        saves=pd.DataFrame(save_rows),
        oneonones=pd.DataFrame(oneonone_rows),
        sweep_opps=pd.DataFrame(sweep_rows),
        crosses=pd.DataFrame(cross_rows),
        gk_summary=pd.DataFrame(gk_match_stats),
    )
