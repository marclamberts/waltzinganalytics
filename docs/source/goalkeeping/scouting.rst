Scouting & Ratings
==================

Master Scouting Table
---------------------

:func:`~wa_goalkeeping.build_master_scouting_table` combines:

- Detailed Opta GK distribution, sweeping, claiming, and shot-stopping
  metrics (:func:`~wa_goalkeeping.extract_detailed_gk_opta_metrics`)
- Goalkeeper-perspective ``xSave`` and ``GSAA`` splits
- Scored ``xRebound``, ``x1v1``, ``xSweep``, and ``xClaim`` outputs
- ``xDanger 3.1`` goalkeeper against metrics (:func:`~wa_goalkeeping.extract_xdanger_gk_metrics`)
- Transfermarkt age, club, contract, and market value (:func:`~wa_goalkeeping.scrape_league_gks`, :func:`~wa_goalkeeping.match_opta_to_tm`)

It outputs both ``all_gks`` and ``qual_gks`` (filtered by
``min_minutes_qualified``) with:

- ``Overall_GK_Rating`` (9-pillar composite score)
- ``Scouting_Value_Score`` (performance relative to market value)
- ``Archetype`` classification

Excel Export
------------

:func:`~wa_goalkeeping.export_league_excel` writes a formatted multi-sheet
``.xlsx`` scouting workbook containing qualified rankings, all goalkeepers,
Transfermarkt data, and model validation metrics.
