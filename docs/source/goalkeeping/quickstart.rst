Quickstart
==========

This walkthrough runs the end-to-end goalkeeper scouting pipeline on a
folder of Opta match JSON files.

1. Post-Shot ``xSave`` & GK-perspective ``GSAA``
------------------------------------------------

.. code-block:: python

   import wa_goalkeeping as gk

   RAW_OPTA_DIR = "/path/to/opta_jsons"

   # Extract 46-feature shot-on-target dataset and train out-of-fold ensemble
   xsave_raw = gk.extract_xsave_dataset(RAW_OPTA_DIR)
   xsave_scored, xsave_report = gk.train_elite_xsave(xsave_raw)

   # Parse all GK actions and build GK-perspective shot-stopping leaderboard
   parsed = gk.parse_all_matches(RAW_OPTA_DIR)
   gk_xsave = gk.build_gk_perspective_table(xsave_scored, parsed.gk_summary)

2. Expected models (``xSave``, ``xRebound``, ``x1v1``, ``xSweep``, ``xClaim``)
------------------------------------------------------------------------------

.. code-block:: python

   scored = gk.train_and_score_all(
       shots=parsed.shots,
       saves=parsed.saves,
       oneonones=parsed.oneonones,
       sweep_opps=parsed.sweep_opps,
       crosses=parsed.crosses,
   )

3. Master scouting table & Excel export
---------------------------------------

.. code-block:: python

   opta_detail = gk.extract_detailed_gk_opta_metrics(RAW_OPTA_DIR)
   tm_raw = gk.scrape_league_gks("Eredivisie 2026-2027")
   tm_matched = gk.match_opta_to_tm(opta_detail["gk_name"].tolist(), tm_raw)
   xd31_df = gk.extract_xdanger_gk_metrics("Eredivisie 2026-2027")

   all_gks, qual_gks = gk.build_master_scouting_table(
       opta_detail=opta_detail,
       gk_xsave=gk_xsave,
       saves_df=scored.saves,
       oneonones_df=scored.oneonones,
       sweeps_df=scored.sweep_opps,
       crosses_df=scored.crosses,
       xdanger_df=xd31_df,
       tm_matched_df=tm_matched,
       min_minutes_qualified=270.0,
   )

   gk.export_league_excel(
       all_gks=all_gks,
       tm_raw=tm_raw,
       eval_rows=[vars(e) for e in scored.evals],
       out_path="GK_Scouting.xlsx",
   )
