Expected Models
===============

Every expected model in ``wa_goalkeeping`` is evaluated using
**out-of-fold cross-validation grouped by match** (``GroupKFold`` on
``match_id``, or ``LeaveOneOut`` when sample counts are small). Grouping
by match ensures that shots or actions from the same fixture never leak
between training and validation folds.

1. Post-Shot ``xSave`` Ensemble (46 Features)
---------------------------------------------

:func:`~wa_goalkeeping.extract_xsave_dataset` builds a 46-feature
post-shot dataset from every shot on target in an Opta match folder, and
:func:`~wa_goalkeeping.train_elite_xsave` fits a calibrated multi-family
ensemble (blending ``LightGBM``, ``XGBoost``, ``HistGradientBoosting``,
and ``LogisticRegression`` with ``SLSQP`` log-loss weight optimization).

What the 46 features capture:

- **Shot geometry** -- Euclidean distance to goal, shooting angle,
  centrality, and whether the shot originates inside the 6-yard or
  18-yard box.
- **Goalmouth placement** -- Opta goalmouth ``y`` and ``z`` coordinates,
  distance from goal center, distance from nearest post, and height
  tier (low / mid / high).
- **Shot mechanics & assist context** -- body part (foot / header /
  other), first-touch / volley / big-chance / fast-break qualifiers,
  swerve / deflection flags, and preceding pass type (cross, through
  ball, set piece).
- **Game state** -- match minute, score differential, and home/away.

Goalkeeper-perspective ``GSAA`` & splits
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

:func:`~wa_goalkeeping.build_gk_perspective_table` flips goalmouth
coordinates into the **goalkeeper's own left/right frame of reference**
and aggregates out-of-fold predictions into:

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Column
     - Meaning
   * - ``Save_pct`` / ``xSave_pct``
     - Actual save percentage vs. expected save percentage from shot difficulty.
   * - ``Save_pct_above_exp``
     - ``Save_pct - xSave_pct`` (percentage points above expected).
   * - ``GSAA``
     - **Goals Saved Above Average**: ``sum(1 - xSave) - goals_conceded``. Positive = prevented more goals than an average keeper.
   * - ``GSAA_GK_Left`` / ``GSAA_GK_Center`` / ``GSAA_GK_Right``
     - ``GSAA`` split by dive direction from the goalkeeper's perspective.
   * - ``GSAA_Low`` / ``GSAA_High``
     - ``GSAA`` split by shot height in the goalmouth.
   * - ``GSAA_NearPost`` / ``GSAA_FarPost``
     - ``GSAA`` split by whether the shot targets the near or far post relative to shot origin.

.. figure:: ../_static/gk/02_xsave_gk_leaderboard_fog.png
   :alt: Post-Shot xSave goalkeeper leaderboard in Fog style
   :align: center
   :width: 640px
   :class: wa-figure

   Goalkeeper shot-stopping leaderboard comparing actual vs. expected save performance.

.. figure:: ../_static/gk/03_xsave_gk_zones_fog.png
   :alt: Goalkeeper perspective GSAA directional zones
   :align: center
   :width: 640px
   :class: wa-figure

   Goalkeeper-perspective directional ``GSAA`` splits (``GK_Left``, ``GK_Center``, ``GK_Right``).

2. Five Core Action Models (``train_and_score_all``)
----------------------------------------------------

:func:`~wa_goalkeeping.parse_all_matches` extracts five distinct
goalkeeper event tables from Opta JSONs, and
:func:`~wa_goalkeeping.train_and_score_all` benchmarks candidate model
families (``LogReg_L2``, ``LightGBM``, ``XGBoost``, ``HistGradientBoosting``)
on each task and scores every event out-of-fold:

.. list-table::
   :header-rows: 1
   :widths: 15 25 30 30

   * - Model
     - Event universe
     - Target
     - Key GK output metrics
   * - **xSave**
     - Shots on target
     - Saved vs. goal conceded
     - ``xSave``, ``GSAA``
   * - **xRebound**
     - Keeper saves
     - Dangerous rebound (``parried_danger``) vs. clean hold
     - ``Danger_Rebounds_Prevented``, ``Clean_Catches_Above_Exp``
   * - **x1v1**
     - 1-on-1 duels
     - Duel won / shot saved vs. goal
     - ``OneOnOne_Won_Above_Exp``
   * - **xSweep**
     - Defensive sweep opportunities
     - Successful sweep outside box
     - ``Sweeps_Above_Exp``, ``Sweeps_Above_Exp_p90``
   * - **xClaim**
     - Open-play & set-piece crosses
     - Clean claim vs. no intervention / punch
     - ``Clean_Claims_Above_Exp``, ``Claim_Interventions_Above_Exp``

.. figure:: ../_static/gk/11_gk_1v1_and_rebounds_fog.png
   :alt: 1v1 duel and rebound control Fog plot
   :align: center
   :width: 640px
   :class: wa-figure

   1v1 duel overperformance vs. dangerous-rebound prevention.

.. figure:: ../_static/gk/08_gk_sweeping_vs_claiming_fog.png
   :alt: Sweeping vs claiming proactive box command
   :align: center
   :width: 640px
   :class: wa-figure

   Sweeping outside the box (``Sweeps_Above_Exp_p90``) vs. cross claiming (``Clean_Claims_Above_Exp_p90``).

3. Advanced Models
------------------

:func:`~wa_goalkeeping.compute_all_advanced_gk_models` computes
additional situational models (including post-shot and spatial context)
and returns ``AdvancedEval`` validation summaries.
