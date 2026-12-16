Installation
============

.. code-block:: bash

   pip install wa-goalkeeping

To install from source inside the ``waltzinganalytics`` monorepo:

.. code-block:: bash

   git clone https://github.com/marclamberts/waltzinganalytics.git
   cd waltzinganalytics
   pip install -e packages/wa-goalkeeping

Requirements
------------

- Python 3.11+
- ``pandas >= 2.2``, ``numpy >= 2.0``, ``scipy >= 1.12``
- ``scikit-learn >= 1.5``, ``lightgbm >= 4.3``, ``xgboost >= 2.0``, ``joblib >= 1.3``
- ``requests >= 2.31``, ``beautifulsoup4 >= 4.12``, ``lxml >= 5.0`` (Transfermarkt scraping)
- ``openpyxl >= 3.1`` (formatted Excel scouting workbooks)
- ``matplotlib >= 3.8``, ``seaborn >= 0.13``, ``mplsoccer >= 1.2`` (Fog-style pitch & scouting visuals)

Input data
----------

``wa_goalkeeping`` reads Opta / Stats Perform match event JSON exports
(``matchDetails`` and ``event`` keys with ``typeId`` and ``qualifier``
lists) from a league folder via :func:`~wa_goalkeeping.extract_xsave_dataset`,
:func:`~wa_goalkeeping.parse_all_matches`, and
:func:`~wa_goalkeeping.extract_detailed_gk_opta_metrics`.
