wa-goalkeeping
==============

.. toctree::
   :maxdepth: 2
   :caption: wa-goalkeeping
   :hidden:

   installation
   quickstart
   models
   scouting
   cli_and_visuals

.. note::

   This package is under active development. Feedback, bug reports, or
   questions? Reach out at marc@waltzinganalytics.com.

**Goalkeeper scouting and expected-models suite, in pandas.** Traditional
goalkeeper statistics like save percentage and clean sheets conflate
team defending with individual skill -- a keeper behind a low block faces
easier shots and posts a higher save percentage than one conceding
high-value 1v1s. ``wa_goalkeeping`` separates shot difficulty from
goalkeeper execution across every phase of goalkeeping:

- **Shot-stopping** -- 46-feature Post-Shot ``xSave`` ensemble with
  goalkeeper-perspective ``GSAA`` (Goals Saved Above Average) and
  directional/height/post splits (``GK_Left``, ``GK_Center``,
  ``GK_Right``, ``Low``, ``High``, ``NearPost``, ``FarPost``).
- **Rebound control & 1v1 duels** -- ``xRebound`` (dangerous rebound vs.
  clean hold) and ``x1v1`` (1-on-1 save/smother probability).
- **Proactive box command** -- ``xSweep`` (sweeper-keeper interventions
  outside the box) and ``xClaim`` (cross-claiming success).
- **Recruitment & scouting** -- Empirical-Bayes shrunk 9-pillar
  0-100 ratings, ``Overall_GK_Rating``, ``Scouting_Value_Score``,
  Transfermarkt valuation matching, ``xDanger 3.1`` integration,
  Fog-style visuals, and formatted Excel workbooks.

.. figure:: ../_static/gk/01_xsave_goalmouth_fog.png
   :alt: Post-Shot xSave goalmouth probability surface in Fog style
   :align: center
   :width: 640px
   :class: wa-figure

   Post-Shot ``xSave`` goalmouth probability surface rendered with ``wa_goalkeeping.fog_style``.

First five lines
----------------

.. code-block:: python

   import wa_goalkeeping as gk

   xsave_raw = gk.extract_xsave_dataset("/path/to/opta_jsons")
   xsave_scored, xsave_report = gk.train_elite_xsave(xsave_raw)

   parsed = gk.parse_all_matches("/path/to/opta_jsons")
   gk_xsave = gk.build_gk_perspective_table(xsave_scored, parsed.gk_summary)

Guide contents
--------------

- :doc:`installation` -- install ``wa-goalkeeping`` and prepare Opta JSON inputs.
- :doc:`quickstart` -- run the full scouting and expected-models workflow end to end.
- :doc:`models` -- how ``xSave``, ``xRebound``, ``x1v1``, ``xSweep``, ``xClaim``, and ``GSAA`` splits are built and validated.
- :doc:`scouting` -- Empirical-Bayes shrinkage, the 9-pillar rating system, archetypes, Transfermarkt, and Excel export.
- :doc:`cli_and_visuals` -- CLI commands (``wa-goalkeeping-scout``, ``wa-goalkeeping-xsave``, ``wa-goalkeeping-visuals``) and Fog-style charts.

Install
-------

.. code-block:: bash

   pip install wa-goalkeeping
