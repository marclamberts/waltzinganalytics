Scouting & Ratings
==================

Raw "above expected" totals can mislead when a backup goalkeeper plays
only 180 minutes and saves two difficult shots.
:func:`~wa_goalkeeping.build_master_scouting_table` solves this with
**Empirical-Bayes shrinkage** and **league-calibrated 0-100 ratings**.

Methodology: Shrinkage & Calibration
------------------------------------

1. **Empirical-Bayes shrinkage** -- Every raw overperformance metric is
   shrunk toward zero according to sample exposure:
   ``raw_diff / (exposure + prior_strength)``. A keeper with 5 shots
   faced is pulled strongly toward average; a starter with 90 shots
   faced retains most of their signal.
2. **0-100 calibration** -- Among qualified keepers (default
   ``min_minutes_qualified=270.0``), each pillar index is z-scored and
   mapped to ``68.0 + 11.0 * z``, clipped to ``[35.0, 99.0]``. A score
   of **68** is league-average starter quality; **80+** is top-tier.

The 9-Pillar Composite Rating
-----------------------------

Ten individual pillar ratings feed into four weighted domain indexes,
which combine into ``Overall_GK_Rating``:

.. list-table::
   :header-rows: 1
   :widths: 26 14 60

   * - Domain Index
     - Weight
     - Underlying Pillars & Signals
   * - ``Shot_Stopping_Index``
     - **34%**
     - ``Rating_ShotStopping`` (70%: ``GSAA`` + ``xd31_GSAA``) + ``Rating_1v1`` (30%: ``OneOnOne_Won_Above_Exp``)
   * - ``In_Possession_Index``
     - **24%**
     - ``Rating_Passing`` (35%) + ``Rating_Distribution`` (35%) + ``Rating_BuildUp`` (30%: ``xd31_xd_added``, progressive & long passes, build-up retention)
   * - ``Proactive_Box_Index``
     - **22%**
     - ``Rating_Sweeping`` (35%) + ``Rating_LeavingLine`` (30%) + ``Rating_Claiming`` (35%: sweeps above expected, actions outside 6yd/18yd, smothers, clean claims)
   * - ``Ball_Control_Index``
     - **20%**
     - ``Rating_BallHandling`` (50%) + ``Rating_ReboundSaves`` (50%: clean catches above expected, ball security %, dangerous rebounds prevented)

.. figure:: ../_static/gk/07_gk_5pillar_radar_fog.png
   :alt: Goalkeeper multi-pillar radar comparison in Fog style
   :align: center
   :width: 640px
   :class: wa-figure

   Multi-pillar goalkeeper radar profiles in Waltzing Analytics Fog style.

Recruitment Value & Archetypes
------------------------------

When Transfermarkt data (:func:`~wa_goalkeeping.scrape_league_gks` and
:func:`~wa_goalkeeping.match_opta_to_tm`) is joined:

- **``Scouting_Value_Score``** -- adjusts ``Overall_GK_Rating`` with an
  age bonus (rewarding keepers under 28, capped ``[-4, +7]``) and a
  market-value efficiency term (rewarding high output at lower transfer
  fees, capped ``[-2, +3]``).
- **``Archetype``** -- classifies each keeper into one of six tactical
  profiles:

  - **Complete Modern GK** (``Overall >= 74``, ``In_Possession >= 70``, ``Proactive_Box >= 70``)
  - **Elite Shot-Stopper** (``Shot_Stopping >= 76``, ``In_Possession < 66``)
  - **Ball-Playing Keeper** (``In_Possession >= 74``)
  - **Sweeper-Commander** (``Proactive_Box >= 74``)
  - **Handling & Rebound Specialist** (``Ball_Control >= 74``)
  - **Balanced / Depth GK** (all other profiles)

Excel Scouting Workbook
-----------------------

:func:`~wa_goalkeeping.export_league_excel` exports a formatted,
multi-sheet ``.xlsx`` workbook ready for sporting directors and scouts,
containing qualified rankings, all goalkeepers, Transfermarkt metadata,
and model validation metrics.
