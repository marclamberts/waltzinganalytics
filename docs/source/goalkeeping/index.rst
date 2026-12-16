wa-goalkeeping
==============

.. note::

   This package is under active development. Feedback, bug reports, or
   questions? Reach out at marc@waltzinganalytics.com.

**Goalkeeper scouting and expected-models suite, in pandas.** Point
``wa_goalkeeping`` at a folder of Opta match JSON exports and get
goalkeeper-perspective shot-stopping (``xSave`` & ``GSAA``), expected
models for every key goalkeeper action (``xRebound``, ``x1v1``,
``xSweep``, ``xClaim``), 9-pillar scouting ratings, Transfermarkt
valuation matching, ``xDanger 3.1`` integration, Fog-style visuals, and
formatted Excel scouting workbooks.

.. code-block:: python

   import wa_goalkeeping as gk

   xsave_raw = gk.extract_xsave_dataset("/path/to/opta_jsons")
   xsave_scored, xsave_report = gk.train_elite_xsave(xsave_raw)

   parsed = gk.parse_all_matches("/path/to/opta_jsons")
   gk_xsave = gk.build_gk_perspective_table(xsave_scored, parsed.gk_summary)

- :doc:`installation` -- install ``wa-goalkeeping`` and its dependencies.
- :doc:`quickstart` -- run the full scouting and expected-models workflow end to end.
- :doc:`models` -- Post-Shot ``xSave`` ensemble, ``xRebound``, ``x1v1``, ``xSweep``, ``xClaim``, and ``GSAA`` splits.
- :doc:`scouting` -- 9-pillar ratings, archetypes, Transfermarkt matching, ``xDanger 3.1``, and Excel export.
- :doc:`cli_and_visuals` -- CLI commands (``wa-goalkeeping-scout``, ``wa-goalkeeping-xsave``, ``wa-goalkeeping-visuals``) and Fog-style plots.

Install
-------

.. code-block:: bash

   pip install wa-goalkeeping

See :doc:`installation` for source installation inside the monorepo.

.. toctree::
   :maxdepth: 2
   :caption: wa-goalkeeping
   :hidden:

   installation
   quickstart
   models
   scouting
   cli_and_visuals
