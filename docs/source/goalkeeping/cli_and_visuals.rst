CLI & Visuals
=============

Command-Line Entrypoints
------------------------

Installing ``wa-goalkeeping`` registers three CLI commands:

.. list-table::
   :header-rows: 1
   :widths: 32 68

   * - Command
     - What it does
   * - ``wa-goalkeeping-scout``
     - Runs the full Opta + ``xDanger 3.1`` + Transfermarkt + 9-pillar rating + Excel export pipeline. Supports ``--all-leagues``, ``--league "<name>"``, ``--skip-scrape``, and ``--skip-tm``.
   * - ``wa-goalkeeping-xsave``
     - Trains and validates the 46-feature Post-Shot ``xSave`` ensemble and renders Fog diagnostic charts.
   * - ``wa-goalkeeping-visuals``
     - Renders the full suite of Waltzing Analytics Fog scouting and pitch visuals.

.. code-block:: bash

   # Full multi-league Opta + xDanger 3.1 + Transfermarkt + Excel pipeline
   wa-goalkeeping-scout --all-leagues

   # Single league (skipping web scrapes to re-score local data)
   wa-goalkeeping-scout --league "Eredivisie 2026-2027" --skip-scrape --skip-tm

   # Train & diagnose the 46-feature Post-Shot xSave ensemble
   wa-goalkeeping-xsave

   # Render all Waltzing Analytics Fog scouting & pitch visuals
   wa-goalkeeping-visuals

Fog-Style Visualizations
------------------------

``wa_goalkeeping.fog_style``, ``wa_goalkeeping.visuals``, and
``wa_goalkeeping.pitch_events`` produce dark Fog-themed charts built on
``matplotlib``, ``seaborn``, and ``mplsoccer``:

- Goalmouth ``xSave`` probability surfaces and GK-perspective zone splits
- Shot-stopping leaderboards and difficulty vs. overperformance scatter plots
- Multi-pillar radar charts and archetype comparisons
- Sweeping vs. claiming, 1v1 & rebound control, and distribution vector pitch maps

.. figure:: ../_static/gk/10_gk_distribution_vectors_fog.png
   :alt: Goalkeeper distribution vectors pitch map in Fog style
   :align: center
   :width: 640px
   :class: wa-figure

   Goalkeeper distribution vector profiles rendered on an ``mplsoccer`` pitch.
