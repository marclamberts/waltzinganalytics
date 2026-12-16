CLI & Visuals
=============

Command-Line Entrypoints
------------------------

Installing ``wa-goalkeeping`` registers three CLI commands:

.. code-block:: bash

   # Full multi-league Opta + xDanger 3.1 + Transfermarkt + Excel pipeline
   wa-goalkeeping-scout --all-leagues

   # Single league (skipping web scrapes to re-score local data)
   wa-goalkeeping-scout --league "Eredivisie 2026-2027" --skip-scrape --skip-tm

   # Train & diagnose the 46-feature Post-Shot xSave ensemble
   wa-goalkeeping-xsave

   # Render Waltzing Analytics Fog scouting & pitch visuals
   wa-goalkeeping-visuals

Visualizations
--------------

``wa_goalkeeping.fog_style``, ``wa_goalkeeping.visuals``, and
``wa_goalkeeping.pitch_events`` provide Waltzing Analytics Fog-themed
charts built on ``matplotlib``, ``seaborn``, and ``mplsoccer``:

- Goalmouth ``xSave`` heatmaps and GK-perspective zone splits
- Shot-stopping leaderboards and difficulty vs. overperformance scatter plots
- 5-pillar / 9-pillar radar charts and archetype profiles
- Sweeping vs. claiming, 1v1 & rebound control, and distribution vector pitch maps
