"""Dedicated Post-Shot Expected Save (xSave) model with rich goal-mouth geometry,
pre-shot lateral ball movement, Opta shot qualifiers, and calibrated OOF ensemble.
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from scipy.optimize import minimize
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, SplineTransformer, StandardScaler
from xgboost import XGBClassifier

from .opta_parser import (
    GOAL_HALF_M,
    GOAL_Y,
    PITCH_LENGTH_M,
    PITCH_WIDTH_M,
    _abs_sec,
    _active_gk,
    _parse_lineups_and_gks,
    _qmap,
    _shot_geometry,
    _to_float,
)


def extract_xsave_dataset(data_dir: str | Path) -> pd.DataFrame:
    """Extract all unblocked on-target shots with rich post-shot & sequence features."""
    files = sorted(Path(data_dir).glob("*.json"))
    rows: list[dict[str, Any]] = []

    for fpath in files:
        match_stem = fpath.stem
        match_date = match_stem[:10]
        raw = json.loads(fpath.read_text(encoding="utf-8"))
        events: list[dict[str, Any]] = raw.get("event", [])
        if not events:
            continue

        gk_timeline, player_names, gk_ids, _ = _parse_lineups_and_gks(events)
        teams = list(gk_timeline.keys())
        if len(teams) != 2:
            teams = list({str(e.get("contestantId")) for e in events if e.get("contestantId")})[:2]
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

        for idx, e in enumerate(events):
            tid_ev = e.get("typeId")
            team_id = str(e.get("contestantId"))
            if team_id not in teams:
                continue
            opp_team = _other(team_id)
            t_sec = e["_sec"]
            qm = _qmap(e)

            is_unblocked_saved = tid_ev == 15 and (82 not in qm)
            is_non_og_goal = tid_ev == 16 and (28 not in qm)

            if is_unblocked_saved or is_non_og_goal:
                gk_id, gk_name = _active_gk(gk_timeline, opp_team, t_sec)
                sx = float(e.get("x", 85.0))
                sy = float(e.get("y", 50.0))
                dist_m, angle_rad = _shot_geometry(sx, sy)

                gy = _to_float(qm.get(102), 50.0)
                gz = _to_float(qm.get(103), 15.0)

                # Normalized goal-mouth geometry (Opta posts ~ 45.2..54.8, crossbar ~ 38.0)
                gm_y_norm = np.clip((gy - 50.0) / 4.8, -1.2, 1.2)
                gm_y_abs = abs(gm_y_norm)
                gm_z_norm = np.clip(gz / 38.0, 0.0, 1.2)

                dist_nearest_post_m = min(abs(gy - 45.2), abs(54.8 - gy)) / 9.6 * 7.32
                dist_crossbar_m = max(0.0, (38.0 - gz) / 38.0 * 2.44)
                dist_top_corner = min(
                    math.hypot(gm_y_norm - 1.0, gm_z_norm - 1.0),
                    math.hypot(gm_y_norm + 1.0, gm_z_norm - 1.0),
                )
                dist_bot_corner = min(
                    math.hypot(gm_y_norm - 1.0, gm_z_norm),
                    math.hypot(gm_y_norm + 1.0, gm_z_norm),
                )
                gm_radial_ready = math.hypot(gm_y_abs, gm_z_norm - 0.35)

                # Across-goal trajectory: positive = shot goes across GK toward far post
                cross_goal_sign = -((sy - 50.0) / 50.0) * gm_y_norm
                # 3D flight distance from shot origin to goal-mouth point
                dx_m = max(0.0, (100.0 - sx) / 100.0 * PITCH_LENGTH_M)
                dy_m = (gy - sy) / 100.0 * PITCH_WIDTH_M
                dz_m = gm_z_norm * 2.44
                flight_dist_3d_m = math.sqrt(dx_m * dx_m + dy_m * dy_m + dz_m * dz_m)

                # Preceding event & GK lateral shuffle proxy
                prev_ev = events[idx - 1] if idx > 0 else None
                prev_same = (
                    prev_ev is not None
                    and str(prev_ev.get("contestantId")) == team_id
                    and (t_sec - prev_ev["_sec"]) <= 6.0
                )
                prev_qm = _qmap(prev_ev) if prev_same else {}
                prev_tid = prev_ev.get("typeId") if prev_same else -1
                time_since_prev = min((t_sec - prev_ev["_sec"]) if prev_same else 10.0, 10.0)

                prev_was_pass = prev_tid == 1
                prev_was_through_ball = int(prev_was_pass and (4 in prev_qm))
                prev_was_cross = int(prev_was_pass and (2 in prev_qm))
                prev_was_cutback = int(
                    prev_was_pass
                    and float(prev_ev.get("x", 0.0)) >= 88.0
                    and abs(float(prev_ev.get("y", 50.0)) - 50.0) >= 15.0
                    and abs(_to_float(prev_qm.get(141), 50.0) - 50.0) <= 15.0
                )
                prev_was_rebound = int(
                    idx > 0
                    and (t_sec - events[idx - 1]["_sec"]) <= 5.0
                    and events[idx - 1].get("typeId") in (10, 14, 15, 41)
                )
                if prev_was_pass:
                    py0 = float(prev_ev.get("y", 50.0))
                    py1 = _to_float(prev_qm.get(141), sy)
                    lateral_pass_m = abs(py1 - py0) / 100.0 * PITCH_WIDTH_M
                    gk_shuffle_speed = lateral_pass_m / max(time_since_prev, 0.4)
                else:
                    lateral_pass_m = 0.0
                    gk_shuffle_speed = 0.0

                # Preceding 10s possession tempo, traffic/sightline proxy & defensive chaos
                chain_events = 0
                box_traffic_5s = 0
                prev_was_clearance = 0
                first_chain_x = sx
                first_chain_t = t_sec
                for j in range(idx - 1, max(-1, idx - 18), -1):
                    pe = events[j]
                    dt_back = t_sec - pe["_sec"]
                    if dt_back > 10.0:
                        break
                    pe_team = str(pe.get("contestantId"))
                    pe_tid = pe.get("typeId")
                    if dt_back <= 5.0 and pe_tid in (1, 3, 7, 8, 12, 49, 61):
                        px_raw = float(pe.get("x", 50.0))
                        # Convert defending-team coords to attacking-team coords if needed
                        px_att = px_raw if pe_team == team_id else (100.0 - px_raw)
                        if px_att >= 83.0:
                            box_traffic_5s += 1
                    if dt_back <= 4.0 and pe_team == opp_team and pe_tid == 12:
                        prev_was_clearance = 1
                    if pe_team == team_id and pe_tid in (1, 3, 61):
                        chain_events += 1
                        first_chain_x = float(pe.get("x", sx))
                        first_chain_t = pe["_sec"]
                    elif pe_team != team_id and dt_back > 0.2:
                        break

                chain_dt = max(t_sec - first_chain_t, 0.5)
                poss_chain_speed = max(0.0, (sx - first_chain_x) / 100.0 * PITCH_LENGTH_M / chain_dt)

                prev_cross_inswinger = int(prev_was_cross and (195 in prev_qm))
                prev_cross_outswinger = int(prev_was_cross and (196 in prev_qm))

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

                reaction_diff = (1.0 / (dist_m + 1.5)) * (1.0 + 0.6 * gm_y_abs + 0.4 * gm_z_norm)
                corner_danger_score = gm_y_abs * (0.5 + abs(gm_z_norm - 0.45))
                low_corner_danger = gm_y_abs * max(0.0, 0.35 - gm_z_norm)
                high_corner_danger = gm_y_abs * max(0.0, gm_z_norm - 0.55)
                shot_bearing = math.atan2(abs(sy - GOAL_Y) / 100.0 * PITCH_WIDTH_M, max(0.5, dx_m))
                effective_goal_width_m = 7.32 * math.cos(shot_bearing)

                rows.append(
                    {
                        "match_id": match_stem,
                        "match_date": match_date,
                        "event_id": e.get("id"),
                        "time_min": int(e.get("timeMin", 0)),
                        "score_diff_att": score[team_id] - score[opp_team],
                        "gk_id": gk_id,
                        "gk_name": gk_name,
                        "shooter_id": e.get("playerId"),
                        "shooter_name": player_names.get(e.get("playerId"), e.get("playerId")),
                        "x": sx,
                        "y": sy,
                        "dist_m": dist_m,
                        "log_dist_m": math.log1p(dist_m),
                        "angle_rad": angle_rad,
                        "effective_goal_width_m": effective_goal_width_m,
                        "flight_dist_3d_m": flight_dist_3d_m,
                        "goal_y": gy,
                        "goal_z": gz,
                        "gm_y_norm": gm_y_norm,
                        "gm_y_abs": gm_y_abs,
                        "gm_z_norm": gm_z_norm,
                        "dist_nearest_post_m": dist_nearest_post_m,
                        "dist_crossbar_m": dist_crossbar_m,
                        "dist_top_corner": dist_top_corner,
                        "dist_bot_corner": dist_bot_corner,
                        "gm_radial_ready": gm_radial_ready,
                        "corner_danger_score": corner_danger_score,
                        "low_corner_danger": low_corner_danger,
                        "high_corner_danger": high_corner_danger,
                        "cross_goal_sign": cross_goal_sign,
                        "reaction_diff": reaction_diff,
                        "is_six_yard_box": int((16 in qm) or dist_m < 6.5),
                        "is_big_chance": int(214 in qm),
                        "is_1v1": int(89 in qm),
                        "is_first_touch": int(328 in qm),
                        "is_volley": int(108 in qm or 109 in qm),
                        "is_deflected": int(133 in qm),
                        "is_strong": int(113 in qm),
                        "is_weak": int(114 in qm),
                        "is_swerve": int(120 in qm or 121 in qm),
                        "is_intentional_assist": int(154 in qm),
                        "is_solo_attempt": int(458 in qm),
                        "is_follows_rebound_q": int(215 in qm),
                        "prev_was_through_ball": prev_was_through_ball,
                        "prev_was_cross": prev_was_cross,
                        "prev_cross_inswinger": prev_cross_inswinger,
                        "prev_cross_outswinger": prev_cross_outswinger,
                        "prev_was_cutback": prev_was_cutback,
                        "prev_was_rebound": prev_was_rebound,
                        "prev_was_clearance": prev_was_clearance,
                        "time_since_prev": time_since_prev,
                        "lateral_pass_m": lateral_pass_m,
                        "gk_shuffle_speed": min(gk_shuffle_speed, 25.0),
                        "poss_chain_events": chain_events,
                        "poss_chain_speed": min(poss_chain_speed, 20.0),
                        "box_traffic_5s": box_traffic_5s,
                        "body_part": body_part,
                        "play_ctx": play_ctx,
                        "is_saved": int(tid_ev == 15),
                        "is_goal": int(tid_ev == 16),
                    }
                )

            if tid_ev == 16:
                if 28 in qm:
                    score[opp_team] += 1
                else:
                    score[team_id] += 1

    return pd.DataFrame(rows)


def expected_calibration_error(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for i in range(n_bins):
        mask = (y_prob >= bins[i]) & (y_prob < bins[i + 1] if i < n_bins - 1 else y_prob <= bins[i + 1])
        if mask.sum() > 0:
            ece += (mask.sum() / len(y_true)) * abs(y_true[mask].mean() - y_prob[mask].mean())
    return float(ece)


@dataclass
class XSaveReport:
    n_samples: int
    save_rate: float
    baseline_log_loss: float
    models: dict[str, dict[str, float]]
    ensemble_weights: dict[str, float]
    ensemble_metrics: dict[str, float]
    subgroup_metrics: list[dict[str, Any]]
    feature_importance: list[dict[str, Any]]


def train_elite_xsave(
    df: pd.DataFrame,
    artifact_dir: Path | None = None,
) -> tuple[pd.DataFrame, XSaveReport]:
    """Train & evaluate a calibrated multi-family OOF ensemble for xSave."""
    num_cols = [
        "time_min",
        "score_diff_att",
        "dist_m",
        "log_dist_m",
        "angle_rad",
        "effective_goal_width_m",
        "flight_dist_3d_m",
        "gm_y_abs",
        "gm_z_norm",
        "dist_nearest_post_m",
        "dist_crossbar_m",
        "dist_top_corner",
        "dist_bot_corner",
        "gm_radial_ready",
        "corner_danger_score",
        "low_corner_danger",
        "high_corner_danger",
        "cross_goal_sign",
        "reaction_diff",
        "is_six_yard_box",
        "is_big_chance",
        "is_1v1",
        "is_first_touch",
        "is_volley",
        "is_deflected",
        "is_strong",
        "is_weak",
        "is_swerve",
        "is_intentional_assist",
        "is_solo_attempt",
        "is_follows_rebound_q",
        "prev_was_through_ball",
        "prev_was_cross",
        "prev_cross_inswinger",
        "prev_cross_outswinger",
        "prev_was_cutback",
        "prev_was_rebound",
        "prev_was_clearance",
        "time_since_prev",
        "lateral_pass_m",
        "gk_shuffle_speed",
        "poss_chain_events",
        "poss_chain_speed",
        "box_traffic_5s",
    ]
    cat_cols = ["body_part", "play_ctx"]

    X = df[num_cols + cat_cols].copy()
    y = df["is_saved"].astype(int).values
    groups = df["match_id"].values

    gkf = list(GroupKFold(n_splits=5).split(X, y, groups=groups))

    # Preprocessors
    spline_cols = ["dist_m", "gm_y_abs", "gm_z_norm", "gm_radial_ready"]
    other_num = [c for c in num_cols if c not in spline_cols]

    prep_linear = ColumnTransformer(
        [
            (
                "spline",
                Pipeline(
                    [
                        ("imp", SimpleImputer(strategy="median")),
                        ("spl", SplineTransformer(n_knots=5, degree=3, include_bias=False)),
                        ("sc", StandardScaler()),
                    ]
                ),
                spline_cols,
            ),
            (
                "num",
                Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]),
                other_num,
            ),
            (
                "cat",
                Pipeline(
                    [
                        ("imp", SimpleImputer(strategy="constant", fill_value="missing")),
                        ("ohe", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
                    ]
                ),
                cat_cols,
            ),
        ]
    )

    prep_tree = ColumnTransformer(
        [
            ("num", SimpleImputer(strategy="median"), num_cols),
            (
                "cat",
                Pipeline(
                    [
                        ("imp", SimpleImputer(strategy="constant", fill_value="missing")),
                        ("ohe", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
                    ]
                ),
                cat_cols,
            ),
        ]
    )

    candidates: dict[str, Pipeline] = {
        "Spline_LogReg": Pipeline(
            [
                ("prep", prep_linear),
                ("clf", LogisticRegression(C=0.45, max_iter=1500, random_state=42)),
            ]
        ),
        "LightGBM": Pipeline(
            [
                ("prep", prep_tree),
                (
                    "clf",
                    LGBMClassifier(
                        n_estimators=160,
                        learning_rate=0.03,
                        num_leaves=10,
                        min_child_samples=35,
                        colsample_bytree=0.75,
                        subsample=0.8,
                        reg_alpha=1.5,
                        reg_lambda=3.0,
                        n_jobs=1,
                        random_state=42,
                        verbose=-1,
                    ),
                ),
            ]
        ),
        "XGBoost": Pipeline(
            [
                ("prep", prep_tree),
                (
                    "clf",
                    XGBClassifier(
                        n_estimators=160,
                        learning_rate=0.03,
                        max_depth=3,
                        min_child_weight=18,
                        subsample=0.8,
                        colsample_bytree=0.75,
                        reg_alpha=1.5,
                        reg_lambda=4.0,
                        eval_metric="logloss",
                        n_jobs=1,
                        random_state=42,
                    ),
                ),
            ]
        ),
        "HistGB": Pipeline(
            [
                ("prep", prep_tree),
                (
                    "clf",
                    HistGradientBoostingClassifier(
                        max_iter=140,
                        learning_rate=0.03,
                        max_leaf_nodes=10,
                        min_samples_leaf=35,
                        l2_regularization=3.0,
                        random_state=42,
                    ),
                ),
            ]
        ),
        "ExtraTrees": Pipeline(
            [
                ("prep", prep_tree),
                (
                    "clf",
                    ExtraTreesClassifier(
                        n_estimators=300,
                        max_depth=8,
                        min_samples_leaf=14,
                        max_features=0.6,
                        n_jobs=1,
                        random_state=42,
                    ),
                ),
            ]
        ),
    }

    oof_preds: dict[str, np.ndarray] = {}
    model_metrics: dict[str, dict[str, float]] = {}

    for name, pipe in candidates.items():
        oof = np.zeros(len(df), dtype=float)
        for tr_idx, va_idx in gkf:
            pipe.fit(X.iloc[tr_idx], y[tr_idx])
            oof[va_idx] = pipe.predict_proba(X.iloc[va_idx])[:, 1]
        oof = np.clip(oof, 1e-5, 1.0 - 1e-5)
        oof_preds[name] = oof
        model_metrics[name] = {
            "log_loss": float(log_loss(y, oof)),
            "brier": float(brier_score_loss(y, oof)),
            "roc_auc": float(roc_auc_score(y, oof)),
            "ece": expected_calibration_error(y, oof),
        }

    # Nested out-of-fold simplex blend optimization (so ensemble weights are also OOF-validated)
    names = list(candidates.keys())
    P = np.column_stack([oof_preds[k] for k in names])
    oof_ens = np.zeros(len(df), dtype=float)
    fold_weights = []

    for tr_idx, va_idx in gkf:
        P_tr, y_tr = P[tr_idx], y[tr_idx]

        def _obj(w: np.ndarray) -> float:
            w = w / w.sum()
            pred = np.clip(P_tr @ w, 1e-5, 1.0 - 1e-5)
            return float(log_loss(y_tr, pred))

        res = minimize(
            _obj,
            x0=np.ones(len(names)) / len(names),
            bounds=[(0.0, 1.0)] * len(names),
            method="SLSQP",
        )
        w_opt = res.x / res.x.sum()
        fold_weights.append(w_opt)
        oof_ens[va_idx] = np.clip(P[va_idx] @ w_opt, 1e-5, 1.0 - 1e-5)

    mean_w = np.mean(fold_weights, axis=0)
    mean_w = mean_w / mean_w.sum()
    weights_dict = {k: round(float(w), 4) for k, w in zip(names, mean_w)}

    base_ll = float(log_loss(y, np.full(len(y), y.mean())))
    ens_metrics = {
        "log_loss": float(log_loss(y, oof_ens)),
        "brier": float(brier_score_loss(y, oof_ens)),
        "roc_auc": float(roc_auc_score(y, oof_ens)),
        "ece": expected_calibration_error(y, oof_ens),
        "skill_pct": (base_ll - float(log_loss(y, oof_ens))) / base_ll * 100.0,
    }

    out_df = df.copy()
    out_df["xSave"] = oof_ens
    out_df["PSxG"] = 1.0 - oof_ens

    # Subgroup calibration audit
    subgroups = {
        "Close Range (<8m)": out_df["dist_m"] < 8.0,
        "Box Mid (8-16.5m)": (out_df["dist_m"] >= 8.0) & (out_df["dist_m"] <= 16.5),
        "Long Range (>16.5m)": out_df["dist_m"] > 16.5,
        "Headers": out_df["body_part"] == "head",
        "1-on-1s": out_df["is_1v1"] == 1,
        "Big Chances": out_df["is_big_chance"] == 1,
        "Corner/Top-Corner Shots": out_df["dist_top_corner"] < 0.55,
        "Central Shots": out_df["gm_y_abs"] < 0.35,
        "Penalties": out_df["play_ctx"] == "penalty",
    }
    sub_rows = []
    for label, mask in subgroups.items():
        if mask.sum() == 0:
            continue
        sub_rows.append(
            {
                "subgroup": label,
                "n": int(mask.sum()),
                "actual_save_rate": round(float(out_df.loc[mask, "is_saved"].mean()), 4),
                "mean_xSave": round(float(out_df.loc[mask, "xSave"].mean()), 4),
                "diff": round(float(out_df.loc[mask, "is_saved"].mean() - out_df.loc[mask, "xSave"].mean()), 4),
            }
        )

    # Out-of-fold permutation importance on the best single tree/linear family (by log_loss)
    best_single = min(model_metrics, key=lambda k: model_metrics[k]["log_loss"])
    imp_pipe = candidates[best_single]
    imp_accum = np.zeros(len(num_cols) + len(cat_cols), dtype=float)
    for tr_idx, va_idx in gkf:
        imp_pipe.fit(X.iloc[tr_idx], y[tr_idx])
        perm = permutation_importance(
            imp_pipe,
            X.iloc[va_idx],
            y[va_idx],
            scoring="neg_log_loss",
            n_repeats=5,
            random_state=42,
            n_jobs=1,
        )
        imp_accum += perm.importances_mean / len(gkf)

    feat_imp_rows = sorted(
        [
            {"feature": col, "log_loss_importance": round(float(val), 5)}
            for col, val in zip(num_cols + cat_cols, imp_accum)
        ],
        key=lambda r: r["log_loss_importance"],
        reverse=True,
    )

    # Fit final production pipelines on all shots for future match scoring
    if artifact_dir is not None:
        artifact_dir.mkdir(parents=True, exist_ok=True)
        fitted_models = {}
        for name, pipe in candidates.items():
            pipe.fit(X, y)
            fitted_models[name] = pipe
        joblib.dump(
            {
                "models": fitted_models,
                "weights": weights_dict,
                "num_cols": num_cols,
                "cat_cols": cat_cols,
            },
            artifact_dir / "xsave_ensemble.joblib",
        )

    report = XSaveReport(
        n_samples=len(df),
        save_rate=float(y.mean()),
        baseline_log_loss=base_ll,
        models=model_metrics,
        ensemble_weights=weights_dict,
        ensemble_metrics=ens_metrics,
        subgroup_metrics=sub_rows,
        feature_importance=feat_imp_rows,
    )
    out_df = add_gk_perspective_columns(out_df)
    return out_df, report


def add_gk_perspective_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Add goalkeeper-centric spatial coordinates, dive distances, and zone labels."""
    out = df.copy()
    # Opta: y=100 is attacker's left, so from GK's perspective facing the pitch,
    # (50 - y) > 0 is GK's LEFT, (50 - y) < 0 is GK's RIGHT.
    out["gk_shot_y_m"] = (50.0 - out["y"]) / 100.0 * PITCH_WIDTH_M
    out["gm_y_gk_m"] = np.clip((50.0 - out["goal_y"]) / 9.6 * GOAL_HALF_M * 2.0, -4.0, 4.0)
    out["gm_z_gk_m"] = np.clip(out["goal_z"] / 38.0 * 2.44, 0.0, 2.6)
    # Distance in meters from GK ready stance (0m lateral, 0.85m chest/hip height)
    out["gk_dive_dist_m"] = np.hypot(out["gm_y_gk_m"], out["gm_z_gk_m"] - 0.85)

    out["gk_zone_lr"] = np.where(
        out["gm_y_gk_m"] > 1.15,
        "GK_Left",
        np.where(out["gm_y_gk_m"] < -1.15, "GK_Right", "GK_Center"),
    )
    out["gk_zone_height"] = np.where(
        out["gm_z_gk_m"] < 0.80,
        "Low",
        np.where(out["gm_z_gk_m"] > 1.60, "High", "Mid"),
    )
    # Near post vs Far post from GK's perspective
    same_side = (out["gk_shot_y_m"] * out["gm_y_gk_m"]) > 0
    out["post_side"] = np.where(
        out["gk_zone_lr"] == "GK_Center",
        "Center",
        np.where(same_side, "Near_Post", "Far_Post"),
    )
    return out


def build_gk_perspective_table(
    scored_df: pd.DataFrame,
    gk_minutes_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Aggregate xSave & GSAA from the Goalkeeper's perspective with directional/zone splits."""
    df = add_gk_perspective_columns(scored_df) if "gm_y_gk_m" not in scored_df.columns else scored_df.copy()
    df["gsaa_ev"] = df["is_saved"] - df["xSave"]  # == PSxG - is_goal

    base = (
        df.groupby(["gk_id", "gk_name"], as_index=False)
        .agg(
            matches=("match_id", "nunique"),
            shots_faced=("is_saved", "count"),
            saves=("is_saved", "sum"),
            goals_conceded=("is_goal", "sum"),
            xSave_sum=("xSave", "sum"),
            PSxG_faced=("PSxG", "sum"),
            GSAA=("gsaa_ev", "sum"),
            avg_shot_dist_m=("dist_m", "mean"),
            avg_dive_dist_m=("gk_dive_dist_m", "mean"),
        )
    )
    if gk_minutes_df is not None and not gk_minutes_df.empty:
        mins = gk_minutes_df.groupby("gk_id", as_index=False)["minutes"].sum()
        base = base.merge(mins, on="gk_id", how="left")
        base["minutes"] = base["minutes"].fillna(base["matches"] * 90.0)
    else:
        base["minutes"] = base["matches"] * 90.0

    base["n90"] = (base["minutes"] / 90.0).clip(lower=0.1)
    base["PSxG_per_shot"] = base["PSxG_faced"] / base["shots_faced"]
    base["Save_pct"] = base["saves"] / base["shots_faced"] * 100.0
    base["xSave_pct"] = base["xSave_sum"] / base["shots_faced"] * 100.0
    base["Save_pct_above_exp"] = base["Save_pct"] - base["xSave_pct"]
    base["GSAA_p90"] = base["GSAA"] / base["n90"]
    base["GSAA_per_100_SoT"] = base["GSAA"] / base["shots_faced"] * 100.0

    # Directional & zone GSAA splits from GK perspective
    splits = {
        "GSAA_GK_Left": df["gk_zone_lr"] == "GK_Left",
        "GSAA_GK_Center": df["gk_zone_lr"] == "GK_Center",
        "GSAA_GK_Right": df["gk_zone_lr"] == "GK_Right",
        "GSAA_Low": df["gk_zone_height"] == "Low",
        "GSAA_High": df["gk_zone_height"] == "High",
        "GSAA_NearPost": df["post_side"] == "Near_Post",
        "GSAA_FarPost": df["post_side"] == "Far_Post",
        "GSAA_Close_8m": df["dist_m"] < 8.0,
        "GSAA_Long_16m": df["dist_m"] > 16.5,
    }
    for col, mask in splits.items():
        sub = df[mask].groupby("gk_id", as_index=False)["gsaa_ev"].sum().rename(columns={"gsaa_ev": col})
        base = base.merge(sub, on="gk_id", how="left")
        base[col] = base[col].fillna(0.0)

    return base.sort_values("GSAA", ascending=False).reset_index(drop=True)
