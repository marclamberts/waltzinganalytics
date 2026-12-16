Waltzing Analytics
==================

.. note::

   These packages are under active development. Feedback, bug reports, or
   questions? Reach out at marc@waltzinganalytics.com.

Football analytics Python packages by **Waltzing Analytics** -- built for
Opta, StatsBomb and IMPECT event data, tidy pandas workflows, and
`mplsoccer <https://mplsoccer.readthedocs.io>`_ visualizations.

Packages
--------

``waltzinganalytics`` hosts two independent Python packages:

- :doc:`setpieces/index` (``pip install wa-setpieces``) -- Set-piece
  analytics in pandas: corners, free kicks, throw-ins, penalties, goal
  kicks and kick-offs from Opta, StatsBomb and IMPECT event data, with
  second phases, retention, xT value models, 0-100 ratings, routine
  taxonomies, HTML/Excel reports and 39 gallery plots.
- :doc:`goalkeeping/index` (``pip install wa-goalkeeping``) -- Goalkeeper
  scouting and expected-models suite: 46-feature Post-Shot ``xSave``
  ensemble, ``xRebound``, ``x1v1``, ``xSweep``, ``xClaim``, goalkeeper-perspective
  ``GSAA`` directional splits, 9-pillar ratings, Transfermarkt & ``xDanger 3.1``
  integration, Fog-style visuals and Excel scouting workbooks.

Quick install
-------------

.. code-block:: bash

   pip install wa-setpieces       # set-piece analytics
   pip install wa-goalkeeping     # goalkeeper expected models & scouting

.. toctree::
   :maxdepth: 2
   :caption: Packages
   :hidden:

   setpieces/index
   goalkeeping/index
