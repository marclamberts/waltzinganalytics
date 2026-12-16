"""Six next-generation out-of-fold Goalkeeper Models:
1. xPrevent          - Pre-shot xG prevented by sweeping, claiming & smothering
2. xRebound_Cost     - Continuous second-phase rebound xG conceded within 8s
3. xPressEscape      - GK pass completion above expected + turnover xG cost (15s)
4. xClaim_DecisionIQ - Optimal 'Come vs Stay' cross policy & Decision Value Added
5. xSave_DoubleSave  - Rapid-recovery scramble reflex GSAA (shots <= 5s after GK action)
6. xSave_Leverage    - Clutch GSAA & Points Added Above Expected (PAAE)
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import log_loss, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from .opta_parser import _abs_sec, _active_gk, _parse_lineups_and_gks, _qmap, _shot_geometry, _to_float


@dataclass
class AdvancedEval:
    name: str
    n_samples: int
    metric_name: str
    metric_value: float
    baseline_value: float


def _oof_clf(df: pd.DataFrame, target: str, num_cols: list[str], cat_cols: list[str]) -> tuple[np.ndarray, float, float]:
    X = df[num_cols + cat_cols].copy()
    y = df[target].astype(int).values
    if len(np.unique(y)) < 2:
        p = np.full(len(y), float(y.mean()), dtype=float)
        return p, 0.5, 0.0

    prep = ColumnTransformer(
        [
            ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), num_cols),
            (
                "cat",
                Pipeline([("imp", SimpleImputer(strategy="constant", fill_value="missing")), ("ohe", OneHotEncoder(handle_unknown="ignore", sparse_output=False))]),
                cat_cols,
            ),
        ]
    )
    pipe = Pipeline([("prep", prep), ("clf", HistGradientBoostingClassifier(max_iter=110, learning_rate=0.04, max_leaf_nodes=12, min_samples_leaf=30, l2_regularization=2.0, random_state=42))])
    n_splits = min(5, max(2, df["match_id"].nunique()))
    gkf = GroupKFold(n_splits=n_splits)
    oof = np.zeros(len(df), dtype=float)
    for tr, va in gkf.split(X, y, groups=df["match_id"].values):
        if len(np.unique(y[tr])) < 2:
            oof[va] = float(y[tr].mean())
            continue
        pipe.fit(X.iloc[tr], y[tr])
        oof[va] = pipe.predict_proba(X.iloc[va])[:, 1]
    oof = np.clip(oof, 1e-4, 1.0 - 1e-4)
    return oof, float(roc_auc_score(y, oof)), float(log_loss(y, oof))


def _oof_reg(df: pd.DataFrame, target: str, num_cols: list[str], cat_cols: list[str]) -> np.ndarray:
    X = df[num_cols + cat_cols].copy()
    y = df[target].astype(float).values
    prep = ColumnTransformer(
        [
            ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), num_cols),
            (
                "cat",
                Pipeline([("imp", SimpleImputer(strategy="constant", fill_value="missing")), ("ohe", OneHotEncoder(handle_unknown="ignore", sparse_output=False))]),
                cat_cols,
            ),
        ]
    )
    pipe = Pipeline([("prep", prep), ("reg", HistGradientBoostingRegressor(max_iter=100, learning_rate=0.04, max_leaf_nodes=10, min_samples_leaf=30, l2_regularization=3.0, random_state=42))])
    n_splits = min(5, max(2, df["match_id"].nunique()))
    gkf = GroupKFold(n_splits=n_splits)
    oof = np.zeros(len(df), dtype=float)
    for tr, va in gkf.split(X, y, groups=df["match_id"].values):
        pipe.fit(X.iloc[tr], y[tr])
        oof[va] = np.clip(pipe.predict(X.iloc[va]), 0.0, 1.0)
    return oof


def _quick_shot_xg_proxy(dist_m: float, angle_rad: float, is_big_chance: int, is_head: int) -> float:
    """Lightweight geometric xG proxy for immediate follow-up shots within 8-15s."""
    logit = -1.35 - 0.11 * dist_m + 1.45 * angle_rad + 1.15 * is_big_chance - 0.35 * is_head
    return float(1.0 / (1.0 + math.exp(-max(-10.0, min(10.0, logit)))))


def compute_all_advanced_gk_models(
    data_dir: Path,
    xsave_scored: pd.DataFrame,
) -> tuple[pd.DataFrame, list[AdvancedEval]]:
    """Run all 6 next-gen GK models and return per-GK aggregated DataFrame + evals."""
    files = sorted(data_dir.glob("*.json"))

    pass_rows: list[dict[str, Any]] = []
    cross_rows: list[dict[str, Any]] = []
    sweep_rows: list[dict[str, Any]] = []
    rebound_rows: list[dict[str, Any]] = []
    # Map (match_id, event_id) -> time_since_last_gk_action for DoubleSave
    shot_recovery_map: dict[tuple[str, Any], float] = {}

    for fpath in files:
        match_stem = fpath.stem
        raw = json.loads(fpath.read_text(encoding="utf-8"))
        events: list[dict[str, Any]] = raw.get("event", [])
        if not events:
            continue

        gk_timeline, player_names, gk_ids, _ = _parse_lineups_and_gks(events)
        teams = list(gk_timeline.keys())
        if len(teams) != 2:
            continue
        for e in events:
            e["_sec"] = _abs_sec(e)
            pid, pname = e.get("playerId"), e.get("playerName")
            if pid and pname and pid not in player_names:
                player_names[pid] = pname
        for tid, tl in gk_timeline.items():
            gk_timeline[tid] = [(s, pid, player_names.get(pid, pid)) for s, pid, _ in tl]

        def _other(tid: str) -> str:
            return teams[1] if tid == teams[0] else teams[0]

        score = {teams[0]: 0, teams[1]: 0}
        last_gk_action_sec: dict[str, float] = {}

        def _future_opp_shot_xg(start_idx: int, t0: float, att_team: str, window_s: float) -> tuple[int, float]:
            max_xg = 0.0
            got_shot = 0
            for j in range(start_idx + 1, min(len(events), start_idx + 28)):
                ne = events[j]
                if ne["_sec"] - t0 > window_s:
                    break
                if str(ne.get("contestantId")) == att_team and ne.get("typeId") in (13, 14, 15, 16):
                    got_shot = 1
                    nqm = _qmap(ne)
                    if ne.get("typeId") == 16 and (28 not in nqm):
                        max_xg = max(max_xg, 0.78)
                    else:
                        d_m, ang = _shot_geometry(float(ne.get("x", 88.0)), float(ne.get("y", 50.0)))
                        max_xg = max(max_xg, _quick_shot_xg_proxy(d_m, ang, int(214 in nqm), int(15 in nqm)))
            return got_shot, max_xg

        for idx, e in enumerate(events):
            tid_ev = e.get("typeId")
            team_id = str(e.get("contestantId"))
            if team_id not in teams:
                continue
            opp_team = _other(team_id)
            t_sec = e["_sec"]
            qm = _qmap(e)
            pid = e.get("playerId")
            is_gk_ev = pid in gk_ids

            # Track last GK action time for DoubleSave
            if tid_ev in (10, 11, 41, 52, 54, 59) and is_gk_ev:
                last_gk_action_sec[str(pid)] = t_sec

            if tid_ev in (15, 16):
                def_gk, _ = _active_gk(gk_timeline, opp_team, t_sec)
                if def_gk and def_gk in last_gk_action_sec:
                    dt_rec = t_sec - last_gk_action_sec[def_gk]
                    if dt_rec >= 0.15:
                        shot_recovery_map[(match_stem, e.get("id"))] = min(dt_rec, 30.0)

            # 1. GK Passes -> xPressEscape + Turnover_Cost
            if tid_ev == 1 and is_gk_ev:
                px, py = float(e.get("x", 5.0)), float(e.get("y", 50.0))
                ex2 = _to_float(qm.get(140), px)
                ey2 = _to_float(qm.get(141), py)
                plen = _to_float(qm.get(212), math.hypot((ex2 - px) * 1.05, (ey2 - py) * 0.68))
                pang = math.atan2((ey2 - py) * 0.68, max(0.5, (ex2 - px) * 1.05))
                prev_ev = events[idx - 1] if idx > 0 else None
                dt_prev = min(t_sec - prev_ev["_sec"], 15.0) if prev_ev else 15.0
                prev_gk_touch = int(prev_ev is not None and str(prev_ev.get("playerId")) == str(pid))
                opp_shot_15s, opp_xg_15s = _future_opp_shot_xg(idx, t_sec, opp_team, 15.0)
                ok = int(e.get("outcome", 0) == 1)

                pass_rows.append(
                    {
                        "match_id": match_stem,
                        "gk_id": pid,
                        "gk_name": player_names.get(pid, pid),
                        "x": px,
                        "y": py,
                        "end_x": ex2,
                        "end_y": ey2,
                        "pass_len": plen,
                        "pass_angle": pang,
                        "is_goal_kick": int(124 in qm),
                        "is_throw": int(123 in qm),
                        "is_first_phase": int(plen < 25.0),
                        "dt_prev": dt_prev,
                        "prev_gk_touch": prev_gk_touch,
                        "score_diff": score[team_id] - score[opp_team],
                        "time_min": int(e.get("timeMin", 0)),
                        "pass_ok": ok,
                        "opp_xg_15s": opp_xg_15s if ok == 0 else 0.0,
                        "prog_gain_m": max(0.0, (ex2 - px) * 1.05) if ok == 1 else 0.0,
                    }
                )

            # 2. GK Saves -> xRebound_Cost (continuous 8s xG)
            if tid_ev == 10 and is_gk_ev:
                _, reb_xg_8s = _future_opp_shot_xg(idx, t_sec, opp_team, 8.0)
                sx = 100.0 - float(e.get("x", 10.0))
                sy = 100.0 - float(e.get("y", 50.0))
                d_m, ang = _shot_geometry(sx, sy)
                rebound_rows.append(
                    {
                        "match_id": match_stem,
                        "gk_id": pid,
                        "gk_name": player_names.get(pid, pid),
                        "dist_m": d_m,
                        "angle_rad": ang,
                        "is_diving": int(179 in qm),
                        "is_feet": int(183 in qm),
                        "is_parried_danger": int(174 in qm),
                        "is_caught": int((176 in qm) or (177 in qm)),
                        "reb_xg_8s": reb_xg_8s,
                    }
                )

            # 3. Box Crosses -> xClaim_DecisionIQ + xPrevent
            if tid_ev == 1 and (2 in qm):
                ex2 = _to_float(qm.get(140), 90.0)
                ey2 = _to_float(qm.get(141), 50.0)
                if ex2 >= 82.0 and 18.0 <= ey2 <= 82.0:
                    gk_id, gk_name = _active_gk(gk_timeline, opp_team, t_sec)
                    intervened = 0
                    for j in range(idx + 1, min(len(events), idx + 10)):
                        ne = events[j]
                        if ne["_sec"] - t_sec > 4.0:
                            break
                        if str(ne.get("contestantId")) == opp_team and ne.get("typeId") in (11, 41) and ne.get("playerId") in gk_ids:
                            intervened = 1
                            break
                    _, danger_8s = _future_opp_shot_xg(idx, t_sec, team_id, 8.0)
                    d_goal, _ = _shot_geometry(ex2, ey2)
                    cross_rows.append(
                        {
                            "match_id": match_stem,
                            "gk_id": gk_id,
                            "gk_name": gk_name,
                            "start_x": float(e.get("x", 75.0)),
                            "start_y": float(e.get("y", 50.0)),
                            "end_x": ex2,
                            "end_y": ey2,
                            "end_dist_goal": d_goal,
                            "end_centrality": abs(ey2 - 50.0),
                            "cross_len": _to_float(qm.get(212), 25.0),
                            "is_high": int(155 in qm or 156 in qm),
                            "cross_ctx": "corner" if 5 in qm else ("free_kick" if 6 in qm else "open_play"),
                            "intervened": intervened,
                            "danger_8s": danger_8s,
                        }
                    )

            # 4. Sweeping Opps -> xPrevent
            if tid_ev == 1 and (2 not in qm) and (5 not in qm) and (6 not in qm):
                px, py = float(e.get("x", 50.0)), float(e.get("y", 50.0))
                ex2 = _to_float(qm.get(140), px)
                ey2 = _to_float(qm.get(141), py)
                is_tb = int(4 in qm)
                is_long = int((1 in qm) or _to_float(qm.get(212), 0.0) >= 32.0)
                if (ex2 >= 72.0 and (is_tb or is_long or px < 65.0)) or (is_tb and ex2 >= 65.0):
                    gk_id, gk_name = _active_gk(gk_timeline, opp_team, t_sec)
                    swept = 0
                    for j in range(idx + 1, min(len(events), idx + 12)):
                        ne = events[j]
                        if ne["_sec"] - t_sec > 5.0:
                            break
                        if str(ne.get("contestantId")) == opp_team and ne.get("playerId") in gk_ids:
                            nx, ny = float(ne.get("x", 0.0)), float(ne.get("y", 50.0))
                            if ne.get("typeId") in (54, 59) or (ne.get("typeId") in (7, 8, 12, 49) and (nx > 16.5 or ny < 21.1 or ny > 78.9)):
                                swept = 1
                                break
                    _, danger_10s = _future_opp_shot_xg(idx, t_sec, team_id, 10.0)
                    d_goal, _ = _shot_geometry(ex2, ey2)
                    sweep_rows.append(
                        {
                            "match_id": match_stem,
                            "gk_id": gk_id,
                            "gk_name": gk_name,
                            "start_x": px,
                            "end_x": ex2,
                            "end_y": ey2,
                            "end_dist_goal": d_goal,
                            "end_centrality": abs(ey2 - 50.0),
                            "is_through_ball": is_tb,
                            "is_long_ball": is_long,
                            "swept": swept,
                            "danger_10s": danger_10s,
                        }
                    )

            if tid_ev == 16:
                if 28 in qm:
                    score[opp_team] += 1
                else:
                    score[team_id] += 1

    evals: list[AdvancedEval] = []

    # --- Fit Model 3: xPressEscape & Turnover Cost ---
    pass_df = pd.DataFrame(pass_rows)
    p_num = ["x", "y", "end_x", "end_y", "pass_len", "pass_angle", "is_goal_kick", "is_throw", "is_first_phase", "dt_prev", "prev_gk_touch", "score_diff", "time_min"]
    xpass_oof, p_auc, p_ll = _oof_clf(pass_df, "pass_ok", p_num, [])
    pass_df["xPass_GK"] = xpass_oof
    pass_df["Pass_OE"] = pass_df["pass_ok"] - pass_df["xPass_GK"]

    failed_p = pass_df[pass_df["pass_ok"] == 0].copy()
    if len(failed_p) >= 50:
        pass_df["xTurnover_Cost"] = 0.0
        to_cost = _oof_reg(failed_p, "opp_xg_15s", p_num, [])
        pass_df.loc[failed_p.index, "xTurnover_Cost"] = to_cost
    else:
        pass_df["xTurnover_Cost"] = 0.0

    evals.append(AdvancedEval("xPressEscape (xPass_GK)", len(pass_df), "ROC-AUC", round(p_auc, 3), 0.5))

    g_pass = (
        pass_df.groupby("gk_id", as_index=False)
        .agg(
            xPass_GK_pct=("xPass_GK", lambda s: float(s.mean() * 100.0)),
            Pass_OE_GK_pct=("Pass_OE", lambda s: float(s.mean() * 100.0)),
            Turnover_xG_Conceded=("opp_xg_15s", "sum"),
            Expected_Turnover_xG=("xTurnover_Cost", "sum"),
            Progressive_Pass_Gain_m=("prog_gain_m", "sum"),
        )
    )
    g_pass["Turnover_Risk_Saved"] = g_pass["Expected_Turnover_xG"] - g_pass["Turnover_xG_Conceded"]

    # --- Fit Model 2: xRebound_Cost ---
    reb_df = pd.DataFrame(rebound_rows)
    r_num = ["dist_m", "angle_rad", "is_diving", "is_feet", "is_parried_danger", "is_caught"]
    reb_df["xRebound_Cost"] = _oof_reg(reb_df, "reb_xg_8s", r_num, [])
    reb_df["Rebound_xG_Saved"] = reb_df["xRebound_Cost"] - reb_df["reb_xg_8s"]
    g_reb = (
        reb_df.groupby("gk_id", as_index=False)
        .agg(
            Expected_Rebound_xG=("xRebound_Cost", "sum"),
            Actual_Rebound_xG=("reb_xg_8s", "sum"),
            Rebound_xG_Saved=("Rebound_xG_Saved", "sum"),
        )
    )
    evals.append(AdvancedEval("xRebound_Cost (8s xG)", len(reb_df), "Mean Pred xG", round(float(reb_df["xRebound_Cost"].mean()), 4), round(float(reb_df["reb_xg_8s"].mean()), 4)))

    # --- Fit Model 4: xClaim_DecisionIQ + Model 1a: Cross xPrevent ---
    cr_df = pd.DataFrame(cross_rows)
    c_num = ["start_x", "start_y", "end_x", "end_y", "end_dist_goal", "end_centrality", "cross_len", "is_high"]
    c_cat = ["cross_ctx"]
    stay_df = cr_df[cr_df["intervened"] == 0]
    come_df = cr_df[cr_df["intervened"] == 1]

    # Train counterfactual models on stay vs come
    prep_c = ColumnTransformer([("num", SimpleImputer(strategy="median"), c_num), ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), c_cat)])
    reg_stay = Pipeline([("prep", prep_c), ("reg", HistGradientBoostingRegressor(max_iter=80, max_leaf_nodes=8, min_samples_leaf=30, l2_regularization=3.0, random_state=42))])
    reg_come = Pipeline([("prep", prep_c), ("reg", HistGradientBoostingRegressor(max_iter=60, max_leaf_nodes=6, min_samples_leaf=15, l2_regularization=4.0, random_state=42))])

    n_splits = min(5, max(2, cr_df["match_id"].nunique()))
    gkf = GroupKFold(n_splits=n_splits)
    e_stay = np.zeros(len(cr_df), dtype=float)
    e_come = np.zeros(len(cr_df), dtype=float)
    for tr, va in gkf.split(cr_df, cr_df["danger_8s"], groups=cr_df["match_id"].values):
        tr_df = cr_df.iloc[tr]
        tr_stay = tr_df[tr_df["intervened"] == 0]
        tr_come = tr_df[tr_df["intervened"] == 1]
        reg_stay.fit(tr_stay[c_num + c_cat], tr_stay["danger_8s"].values)
        e_stay[va] = np.clip(reg_stay.predict(cr_df.iloc[va][c_num + c_cat]), 0.0, 1.0)
        if len(tr_come) >= 20:
            reg_come.fit(tr_come[c_num + c_cat], tr_come["danger_8s"].values)
            e_come[va] = np.clip(reg_come.predict(cr_df.iloc[va][c_num + c_cat]), 0.0, 1.0)
        else:
            e_come[va] = float(come_df["danger_8s"].mean()) if len(come_df) > 0 else 0.01

    cr_df["E_stay"] = e_stay
    cr_df["E_come"] = e_come
    cr_df["should_come"] = (cr_df["E_come"] < cr_df["E_stay"]).astype(int)
    cr_df["optimal_decision"] = (cr_df["intervened"] == cr_df["should_come"]).astype(int)
    cr_df["decision_margin"] = np.abs(cr_df["E_stay"] - cr_df["E_come"])
    cr_df["decision_value"] = np.where(cr_df["optimal_decision"] == 1, cr_df["decision_margin"], -cr_df["decision_margin"])
    cr_df["cross_xPrevent"] = np.where(cr_df["intervened"] == 1, np.maximum(0.0, cr_df["E_stay"] - cr_df["danger_8s"]), 0.0)

    g_cross = (
        cr_df.groupby("gk_id", as_index=False)
        .agg(
            Claim_Decision_IQ_pct=("optimal_decision", lambda s: float(s.mean() * 100.0)),
            Claim_Decision_Value=("decision_value", "sum"),
            Cross_xPrevent=("cross_xPrevent", "sum"),
        )
    )
    evals.append(AdvancedEval("xClaim_DecisionIQ", len(cr_df), "Optimal Policy %", round(float(cr_df["optimal_decision"].mean() * 100.0), 1), 50.0))

    # --- Fit Model 1b: Sweep xPrevent ---
    sw_df = pd.DataFrame(sweep_rows)
    s_num = ["start_x", "end_x", "end_y", "end_dist_goal", "end_centrality", "is_through_ball", "is_long_ball"]
    sw_non = sw_df[sw_df["swept"] == 0]
    prep_s = ColumnTransformer([("num", SimpleImputer(strategy="median"), s_num)])
    reg_sw = Pipeline([("prep", prep_s), ("reg", HistGradientBoostingRegressor(max_iter=80, max_leaf_nodes=8, min_samples_leaf=30, l2_regularization=3.0, random_state=42))])
    e_no_sweep = np.zeros(len(sw_df), dtype=float)
    for tr, va in GroupKFold(n_splits=min(5, max(2, sw_df["match_id"].nunique()))).split(sw_df, sw_df["danger_10s"], groups=sw_df["match_id"].values):
        tr_non = sw_df.iloc[tr]
        tr_non = tr_non[tr_non["swept"] == 0]
        reg_sw.fit(tr_non[s_num], tr_non["danger_10s"].values)
        e_no_sweep[va] = np.clip(reg_sw.predict(sw_df.iloc[va][s_num]), 0.0, 1.0)
    sw_df["E_no_sweep"] = e_no_sweep
    sw_df["sweep_xPrevent"] = np.where(sw_df["swept"] == 1, np.maximum(0.0, sw_df["E_no_sweep"] - sw_df["danger_10s"]), 0.0)
    g_sweep = sw_df.groupby("gk_id", as_index=False)["sweep_xPrevent"].sum().rename(columns={"sweep_xPrevent": "Sweep_xPrevent"})
    evals.append(AdvancedEval("xPrevent (Pre-Shot xG)", len(sw_df) + len(cr_df), "Total xG Prevented", round(float(sw_df["sweep_xPrevent"].sum() + cr_df["cross_xPrevent"].sum()), 2), 0.0))

    # --- Model 5 (DoubleSave) & Model 6 (Clutch / Leverage PAAE) on xsave_scored ---
    xs = xsave_scored.copy()
    xs["dt_last_gk_action"] = [shot_recovery_map.get((m, eid), 30.0) for m, eid in zip(xs["match_id"], xs["event_id"])]
    xs["is_scramble"] = (xs["dt_last_gk_action"] <= 5.0).astype(int)
    xs["gsaa_ev"] = xs["is_saved"] - xs["xSave"]

    # Leverage weight: close game (|diff|<=1) = 1.35 (1.75 after min 70), |diff|==2 = 0.70, |diff|>=3 = 0.30
    sdiff = xs["score_diff_att"].abs()
    tmin = xs.get("time_min", pd.Series(45, index=xs.index))
    raw_lev = np.where(sdiff <= 1, np.where(tmin >= 70, 1.75, 1.35), np.where(sdiff == 2, 0.70, 0.30))
    xs["leverage_w"] = raw_lev / float(np.mean(raw_lev))
    xs["clutch_gsaa_ev"] = xs["leverage_w"] * xs["gsaa_ev"]

    g_xs = (
        xs.groupby("gk_id", as_index=False)
        .agg(
            Scramble_Shots=("is_scramble", "sum"),
            Scramble_GSAA=("gsaa_ev", lambda s: float(s[xs.loc[s.index, "is_scramble"] == 1].sum())),
            Clutch_GSAA=("clutch_gsaa_ev", "sum"),
            Raw_GSAA=("gsaa_ev", "sum"),
        )
    )
    g_xs["Clutch_Delta"] = g_xs["Clutch_GSAA"] - g_xs["Raw_GSAA"]
    g_xs["PAAE_Points_Added"] = g_xs["Clutch_GSAA"] * 0.22
    evals.append(AdvancedEval("xSave_DoubleSave & Clutch", len(xs), "Scramble Shots", float(xs["is_scramble"].sum()), 0.0))

    # Merge all 6 model outputs by gk_id
    out = g_xs.drop(columns=["Raw_GSAA"]).copy()
    for part in (g_reb, g_pass, g_cross, g_sweep):
        out = out.merge(part, on="gk_id", how="outer")
    num_c = [c for c in out.columns if c != "gk_id"]
    out[num_c] = out[num_c].fillna(0.0)
    out["xPrevent_Total"] = out["Sweep_xPrevent"] + out["Cross_xPrevent"]
    return out, evals
