Waltzing Analytics
==================

.. note::

   Both packages are under active development. Feedback, bug reports, or
   questions? Reach out at marc@waltzinganalytics.com.

**Production football analytics in Python & pandas.** ``waltzinganalytics``
is a two-package suite built for Opta, StatsBomb, and IMPECT event
feeds -- turning raw match JSONs and CSVs into tidy DataFrames,
out-of-fold expected-value models, benchmarked 0-100 ratings, and
publication-ready `mplsoccer <https://mplsoccer.readthedocs.io>`_ visuals.

.. raw:: html

   <div class="wa-pkg-grid">
     <div class="wa-pkg-card">
       <div>
         <div class="wa-pkg-tag">Package 1 &middot; Set-Piece Analytics</div>
         <h3>wa-setpieces</h3>
         <p>
           Tag, measure, and rate every corner, free kick, throw-in, penalty,
           goal kick, and kick-off from Opta, StatsBomb, and IMPECT event data
           &mdash; including second phases, retention, xT &amp; shot-value models,
           routine clusters, HTML/Excel reports, and 39 gallery plots.
         </p>
         <pre>pip install "wa-setpieces[viz]"</pre>
       </div>
       <div>
         <a class="wa-pkg-btn" href="setpieces/index.html">Explore wa-setpieces &rarr;</a>
       </div>
     </div>
     <div class="wa-pkg-card">
       <div>
         <div class="wa-pkg-tag">Package 2 &middot; Goalkeeper Scouting</div>
         <h3>wa-goalkeeping</h3>
         <p>
           Evaluate goalkeepers beyond save percentage: 46-feature Post-Shot
           <code>xSave</code> ensemble, <code>GSAA</code> directional splits,
           <code>xRebound</code>, <code>x1v1</code>, <code>xSweep</code>,
           <code>xClaim</code>, Empirical-Bayes 9-pillar ratings, Transfermarkt
           &amp; <code>xDanger 3.1</code> integration, and Fog-style scouting visuals.
         </p>
         <pre>pip install wa-goalkeeping</pre>
       </div>
       <div>
         <a class="wa-pkg-btn" href="goalkeeping/index.html">Explore wa-goalkeeping &rarr;</a>
       </div>
     </div>
   </div>

At a glance
-----------

.. list-table::
   :header-rows: 1
   :widths: 18 41 41

   * - Dimension
     - ``wa-setpieces`` (:doc:`setpieces/index`)
     - ``wa-goalkeeping`` (:doc:`goalkeeping/index`)
   * - **Import**
     - ``import wa_setpieces``
     - ``import wa_goalkeeping as gk``
   * - **Data providers**
     - Opta JSON, StatsBomb JSON, IMPECT CSV
     - Opta JSON (+ Transfermarkt & ``xDanger 3.1``)
   * - **Expected models**
     - xT grid, PSxG / xGOT / situation / multi-outcome shot value
     - 46-feature ``xSave`` ensemble, ``xRebound``, ``x1v1``, ``xSweep``, ``xClaim``
   * - **Ratings & reports**
     - 0-100 team/player ratings, HTML reports, CSV/Excel export
     - Empirical-Bayes 9-pillar ``Overall_GK_Rating``, ``Scouting_Value_Score``, Excel workbooks
   * - **Visuals**
     - 39 runnable ``mplsoccer`` gallery examples (light & dark)
     - Waltzing Analytics Fog-style goalmouth, radar, scatter, and pitch profiles
   * - **CLI commands**
     - ``wa-setpieces``, ``wa-setpieces-convert-corners``
     - ``wa-goalkeeping-scout``, ``wa-goalkeeping-xsave``, ``wa-goalkeeping-visuals``

Visual output examples
----------------------

.. figure:: _static/hero_corners.png
   :alt: wa-setpieces corner delivery map drawn with mplsoccer
   :align: center
   :width: 620px
   :class: wa-figure

   ``wa-setpieces``: Corner delivery map built with ``wa_setpieces.viz.plots.plot_delivery_map``.

.. figure:: _static/gk/01_xsave_goalmouth_fog.png
   :alt: wa-goalkeeping Post-Shot xSave goalmouth probability surface
   :align: center
   :width: 620px
   :class: wa-figure

   ``wa-goalkeeping``: Post-Shot ``xSave`` goalmouth probability surface in Waltzing Analytics Fog style.

.. toctree::
   :maxdepth: 2
   :caption: Packages
   :hidden:

   setpieces/index
   goalkeeping/index
