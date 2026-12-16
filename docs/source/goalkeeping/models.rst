Expected Models
===============

``wa_goalkeeping`` models goalkeeper performance across five core action
families, all evaluated with out-of-fold cross-validation.

Post-Shot ``xSave`` Ensemble
----------------------------

:func:`~wa_goalkeeping.extract_xsave_dataset` and
:func:`~wa_goalkeeping.train_elite_xsave` build a 46-feature post-shot
save probability model combining shot geometry, goalmouth coordinates
(``y``, ``z``), body part, assist type, deflection/swerve qualifiers,
and game state.

:func:`~wa_goalkeeping.build_gk_perspective_table` aggregates out-of-fold
predictions into goalkeeper-perspective metrics:

- ``Save_pct``, ``xSave_pct``, ``Save_pct_above_exp``
- ``GSAA`` (Goals Saved Above Average)
- Directional splits: ``GSAA_GK_Left``, ``GSAA_GK_Center``, ``GSAA_GK_Right``
- Height & post splits: ``GSAA_Low``, ``GSAA_High``, ``GSAA_NearPost``, ``GSAA_FarPost``

Core Action Models
------------------

:func:`~wa_goalkeeping.train_and_score_all` trains and scores five
expected-value models on parsed Opta events from
:func:`~wa_goalkeeping.parse_all_matches`:

- **xSave** -- shot-stopping save probability
- **xRebound** -- probability a save results in a dangerous rebound vs. clean hold
- **x1v1** -- 1v1 save/smother probability
- **xSweep** -- sweeper-keeper action success probability outside the box
- **xClaim** -- cross-claiming success probability

Advanced Models
---------------

:func:`~wa_goalkeeping.compute_all_advanced_gk_models` computes
additional situational models and returns ``AdvancedEval`` diagnostics.
