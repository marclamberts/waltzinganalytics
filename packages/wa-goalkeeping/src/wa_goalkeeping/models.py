"""Five brand-new out-of-fold validated Goalkeeping Expected Models:
1. xSave (Post-Shot Expected Save)
2. xRebound (Expected Rebound & Expected Dangerous Rebound)
3. x1v1 (Expected 1-on-1 Duel Outcome)
4. xSweep (Expected Sweeping Propensity & Success)
5. xClaim (Expected Cross Claiming Propensity & Clean Claim)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from scipy.optimize import minimize
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import GroupKFold, LeaveOneOut
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier


@dataclass
class ModelEvalResult:
    name: str
    best_family: str
    n_samples: int
    positive_rate: float
    log_loss: float
    brier_score: float
    roc_auc: float
    baseline_log_loss: float
    cv_scheme: str
    all_candidates: dict[str, dict[str, float]]


def _make_preprocessor(num_cols: list[str], cat_cols: list[str], scale_num: bool) -> ColumnTransformer:
    num_steps: list[tuple[str, Any]] = [("imputer", SimpleImputer(strategy="median"))]
    if scale_num:
        num_steps.append(("scaler", StandardScaler()))
    transformers: list[tuple[str, Any, list[str]]] = [("num", Pipeline(num_steps), num_cols)]
    if cat_cols:
        cat_pipe = Pipeline(
            [
                ("imputer", SimpleImputer(strategy="constant", fill_value="missing")),
                ("ohe", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
            ]
        )
        transformers.append(("cat", cat_pipe, cat_cols))
    return ColumnTransformer(transformers=transformers, remainder="drop")


def _candidate_pipelines(num_cols: list[str], cat_cols: list[str], small_sample: bool = False) -> dict[str, Pipeline]:
    c_reg = 0.35 if small_sample else 1.0
    candidates: dict[str, Pipeline] = {
        "LogReg_L2": Pipeline(
            [
                ("prep", _make_preprocessor(num_cols, cat_cols, scale_num=True)),
                ("clf", LogisticRegression(C=c_reg, max_iter=1000, random_state=42)),
            ]
        ),
    }
    if not small_sample:
        candidates["LightGBM"] = Pipeline(
            [
                ("prep", _make_preprocessor(num_cols, cat_cols, scale_num=False)),
                (
                    "clf",
                    LGBMClassifier(
                        n_estimators=120,
                        learning_rate=0.04,
                        num_leaves=11,
                        min_child_samples=30,
                        subsample_for_bin=5000,
                        colsample_bytree=0.8,
                        subsample=0.8,
                        reg_alpha=1.0,
                        reg_lambda=2.0,
                        n_jobs=1,
                        random_state=42,
                        verbose=-1,
                    ),
                ),
            ]
        )
        candidates["HistGB"] = Pipeline(
            [
                ("prep", _make_preprocessor(num_cols, cat_cols, scale_num=False)),
                (
                    "clf",
                    HistGradientBoostingClassifier(
                        max_iter=100,
                        learning_rate=0.04,
                        max_leaf_nodes=11,
                        min_samples_leaf=30,
                        l2_regularization=2.0,
                        random_state=42,
                    ),
                ),
            ]
        )
        candidates["XGBoost"] = Pipeline(
            [
                ("prep", _make_preprocessor(num_cols, cat_cols, scale_num=False)),
                (
                    "clf",
                    XGBClassifier(
                        n_estimators=130,
                        learning_rate=0.04,
                        max_depth=3,
                        min_child_weight=18,
                        subsample=0.8,
                        colsample_bytree=0.8,
                        reg_alpha=1.0,
                        reg_lambda=3.0,
                        eval_metric="logloss",
                        n_jobs=1,
                        random_state=42,
                    ),
                ),
            ]
        )
    return candidates


def _fit_oof_select(
    df: pd.DataFrame,
    target_col: str,
    num_cols: list[str],
    cat_cols: list[str],
    model_name: str,
    use_loocv: bool = False,
    group_col: str = "match_id",
) -> tuple[np.ndarray, ModelEvalResult]:
    X = df[num_cols + cat_cols].copy()
    y = df[target_col].astype(int).values
    groups = df[group_col].values

    small = use_loocv or len(df) < 250
    candidates = _candidate_pipelines(num_cols, cat_cols, small_sample=small)

    if use_loocv:
        splitter = list(LeaveOneOut().split(X))
        cv_scheme = f"LOOCV (n={len(df)})"
    else:
        n_splits = min(5, df[group_col].nunique())
        splitter = list(GroupKFold(n_splits=n_splits).split(X, y, groups=groups))
        cv_scheme = f"GroupKFold({n_splits}, by {group_col})"

    best_family = ""
    best_ll = float("inf")
    best_preds = np.full(len(df), y.mean(), dtype=float)
    all_metrics: dict[str, dict[str, float]] = {}
    oof_dict: dict[str, np.ndarray] = {}

    for fam, pipe in candidates.items():
        oof = np.zeros(len(df), dtype=float)
        for tr_idx, va_idx in splitter:
            y_tr = y[tr_idx]
            if len(np.unique(y_tr)) < 2:
                oof[va_idx] = float(y_tr.mean())
                continue
            pipe.fit(X.iloc[tr_idx], y_tr)
            oof[va_idx] = pipe.predict_proba(X.iloc[va_idx])[:, 1]

        oof_clipped = np.clip(oof, 1e-5, 1.0 - 1e-5)
        oof_dict[fam] = oof_clipped
        ll = float(log_loss(y, oof_clipped))
        bs = float(brier_score_loss(y, oof_clipped))
        auc = float(roc_auc_score(y, oof_clipped)) if len(np.unique(y)) > 1 else 0.5
        all_metrics[fam] = {"log_loss": ll, "brier": bs, "roc_auc": auc}
        if ll < best_ll:
            best_ll = ll
            best_family = fam
            best_preds = oof_clipped

    # Nested OOF ensemble across all candidate families when multiple families exist
    if len(oof_dict) >= 2 and not use_loocv:
        fam_names = list(oof_dict.keys())
        P = np.column_stack([oof_dict[k] for k in fam_names])
        oof_ens = np.zeros(len(df), dtype=float)
        for tr_idx, va_idx in splitter:
            P_tr, y_tr = P[tr_idx], y[tr_idx]

            def _obj(w: np.ndarray) -> float:
                w = w / w.sum()
                return float(log_loss(y_tr, np.clip(P_tr @ w, 1e-5, 1.0 - 1e-5)))

            opt = minimize(_obj, x0=np.ones(len(fam_names)) / len(fam_names), bounds=[(0.0, 1.0)] * len(fam_names), method="SLSQP")
            w_opt = opt.x / opt.x.sum()
            oof_ens[va_idx] = np.clip(P[va_idx] @ w_opt, 1e-5, 1.0 - 1e-5)
        ens_ll = float(log_loss(y, oof_ens))
        ens_bs = float(brier_score_loss(y, oof_ens))
        ens_auc = float(roc_auc_score(y, oof_ens)) if len(np.unique(y)) > 1 else 0.5
        all_metrics["OOF_Ensemble"] = {"log_loss": ens_ll, "brier": ens_bs, "roc_auc": ens_auc}
        if ens_ll < best_ll:
            best_ll = ens_ll
            best_family = "OOF_Ensemble"
            best_preds = oof_ens

    base_p = np.full(len(y), np.clip(y.mean(), 1e-5, 1.0 - 1e-5))
    base_ll = float(log_loss(y, base_p))

    # If no feature model beats the out-of-fold base-rate prior (e.g. ultra-rare negatives),
    # fall back to out-of-fold fold-mean prior so we never overfit.
    if best_ll >= base_ll:
        oof_prior = np.zeros(len(df), dtype=float)
        for tr_idx, va_idx in splitter:
            oof_prior[va_idx] = float(y[tr_idx].mean())
        oof_prior = np.clip(oof_prior, 1e-5, 1.0 - 1e-5)
        prior_ll = float(log_loss(y, oof_prior))
        prior_bs = float(brier_score_loss(y, oof_prior))
        prior_auc = float(roc_auc_score(y, oof_prior)) if len(np.unique(y)) > 1 else 0.5
        all_metrics["BaseRate_Prior"] = {"log_loss": prior_ll, "brier": prior_bs, "roc_auc": prior_auc}
        best_family = "BaseRate_Prior"
        best_ll = prior_ll
        best_preds = oof_prior

    res = ModelEvalResult(
        name=model_name,
        best_family=best_family,
        n_samples=len(df),
        positive_rate=float(y.mean()),
        log_loss=best_ll,
        brier_score=all_metrics[best_family]["brier"],
        roc_auc=all_metrics[best_family]["roc_auc"],
        baseline_log_loss=base_ll,
        cv_scheme=cv_scheme,
        all_candidates=all_metrics,
    )
    return best_preds, res


@dataclass
class ScoredEredivisieData:
    shots: pd.DataFrame
    saves: pd.DataFrame
    oneonones: pd.DataFrame
    sweep_opps: pd.DataFrame
    crosses: pd.DataFrame
    evals: list[ModelEvalResult]


def train_and_score_all(
    shots: pd.DataFrame,
    saves: pd.DataFrame,
    oneonones: pd.DataFrame,
    sweep_opps: pd.DataFrame,
    crosses: pd.DataFrame,
) -> ScoredEredivisieData:
    """Train and out-of-fold score all 5 GK expected models."""
    evals: list[ModelEvalResult] = []

    # 1. xSave (Post-Shot Expected Save)
    shots = shots.copy()
    xsave_preds, ev_xsave = _fit_oof_select(
        shots,
        target_col="is_saved",
        num_cols=[
            "dist_m",
            "angle_rad",
            "goal_y",
            "goal_z",
            "gy_center_dist",
            "in_frame",
            "is_big_chance",
            "is_1v1",
            "is_first_touch",
            "is_volley",
            "prev_was_through_ball",
            "prev_was_cross",
            "prev_was_rebound",
            "time_since_prev",
        ],
        cat_cols=["body_part", "play_ctx"],
        model_name="xSave (Post-Shot Expected Save)",
    )
    shots["xSave"] = xsave_preds
    shots["PSxG"] = 1.0 - xsave_preds
    evals.append(ev_xsave)

    # 2. xRebound (Any Parry + Dangerous Rebound)
    saves = saves.copy()
    xreb_any, ev_xreb_any = _fit_oof_select(
        saves,
        target_col="is_rebound_any",
        num_cols=[
            "dist_m",
            "angle_rad",
            "goal_y",
            "goal_z",
            "gy_center_dist",
            "is_big_chance",
            "is_1v1",
            "is_volley",
            "is_free_kick",
            "is_diving",
            "is_feet",
        ],
        cat_cols=["body_part"],
        model_name="xRebound_Any (Parry vs Clean Catch)",
    )
    xreb_danger, ev_xreb_danger = _fit_oof_select(
        saves,
        target_col="is_danger_rebound",
        num_cols=[
            "dist_m",
            "angle_rad",
            "goal_y",
            "goal_z",
            "gy_center_dist",
            "is_big_chance",
            "is_1v1",
            "is_volley",
            "is_free_kick",
            "is_diving",
            "is_feet",
        ],
        cat_cols=["body_part"],
        model_name="xRebound_Danger (Dangerous Rebound)",
    )
    saves["xRebound_Any"] = xreb_any
    saves["xRebound_Danger"] = xreb_danger
    evals.extend([ev_xreb_any, ev_xreb_danger])

    # 3. x1v1 (Expected 1-on-1 Duel GK Win)
    oneonones = oneonones.copy()
    x1v1_preds, ev_x1v1 = _fit_oof_select(
        oneonones,
        target_col="gk_won",
        num_cols=[
            "dist_m",
            "angle_rad",
            "goal_z",
            "gy_center_dist",
            "is_first_touch",
            "is_volley",
            "prev_was_through_ball",
            "time_since_prev",
        ],
        cat_cols=["play_ctx"],
        model_name="x1v1 (Expected 1-on-1 GK Win)",
        use_loocv=True,
    )
    oneonones["x1v1_win"] = x1v1_preds
    evals.append(ev_x1v1)

    # 4. xSweep (Expected Sweeping Propensity & Success)
    sweep_opps = sweep_opps.copy()
    xsweep_att, ev_xsweep_att = _fit_oof_select(
        sweep_opps,
        target_col="swept",
        num_cols=[
            "start_x",
            "start_y",
            "end_x",
            "end_y",
            "end_dist_goal",
            "end_centrality",
            "pass_len",
            "is_through_ball",
            "is_long_ball",
            "score_diff_def",
        ],
        cat_cols=[],
        model_name="xSweep_Attempt (Sweeper Propensity)",
    )
    sweep_opps["xSweep_Attempt"] = xsweep_att
    evals.append(ev_xsweep_att)

    swept_only = sweep_opps[sweep_opps["swept"] == 1].copy()
    xsweep_succ, ev_xsweep_succ = _fit_oof_select(
        swept_only,
        target_col="sweep_success",
        num_cols=["end_dist_goal", "end_centrality", "pass_len", "is_through_ball"],
        cat_cols=[],
        model_name="xSweep_Success (Sweeping Success)",
        use_loocv=True,
    )
    sweep_opps["xSweep_Success"] = np.nan
    sweep_opps.loc[swept_only.index, "xSweep_Success"] = xsweep_succ
    evals.append(ev_xsweep_succ)

    # 5. xClaim (Expected Cross Claiming Propensity & Clean Claim)
    crosses = crosses.copy()
    xclaim_att, ev_xclaim_att = _fit_oof_select(
        crosses,
        target_col="gk_intervened",
        num_cols=[
            "start_x",
            "start_y",
            "end_x",
            "end_y",
            "end_dist_goal",
            "end_centrality",
            "cross_len",
            "is_high_cross",
            "score_diff_def",
        ],
        cat_cols=["cross_ctx", "swing"],
        model_name="xClaim_Attempt (Aerial Intervention Propensity)",
    )
    xclaim_clean, ev_xclaim_clean = _fit_oof_select(
        crosses,
        target_col="claimed_clean",
        num_cols=[
            "start_x",
            "start_y",
            "end_x",
            "end_y",
            "end_dist_goal",
            "end_centrality",
            "cross_len",
            "is_high_cross",
            "score_diff_def",
        ],
        cat_cols=["cross_ctx", "swing"],
        model_name="xClaim_Clean (Expected Clean Claim)",
    )
    crosses["xClaim_Attempt"] = xclaim_att
    crosses["xClaim_Clean"] = xclaim_clean
    evals.extend([ev_xclaim_att, ev_xclaim_clean])

    return ScoredEredivisieData(
        shots=shots,
        saves=saves,
        oneonones=oneonones,
        sweep_opps=sweep_opps,
        crosses=crosses,
        evals=evals,
    )
