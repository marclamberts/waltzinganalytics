from pathlib import Path

import pandas as pd
import pytest

from wa_setpieces import load_events
from wa_setpieces.core.workflow import SetPieceWorkflow, run_workflow
from wa_setpieces.core.xt import XTModel

DATA = Path(__file__).parent / "data" / "sample_match.json"


@pytest.fixture(scope="module")
def events():
    return load_events(DATA).events


@pytest.fixture(scope="module")
def model(events):
    return XTModel.fit(events, x_bins=8, y_bins=6)


def test_run_workflow_rejects_unknown_set_piece_type(events):
    with pytest.raises(ValueError):
        run_workflow(events, "not_a_real_type")


def test_run_workflow_without_model_leaves_value_and_player_rating_none(events):
    result = run_workflow(events, "corner")
    assert isinstance(result, SetPieceWorkflow)
    assert result.added_value is None
    assert result.player_rating is None
    assert result.team_rating is not None
    assert "rating" in result.team_rating.columns


def test_run_workflow_with_model_populates_every_field_for_corner(events, model):
    result = run_workflow(events, "corner", model=model, min_deliveries=1, min_shots=1)
    assert result.set_piece_type == "corner"
    assert not result.summary.empty
    assert not result.team_counts.empty
    assert result.deliveries is not None
    assert result.second_phases is not None
    assert result.retention is not None
    assert result.added_value is not None
    assert not result.report.empty
    assert "rating" in result.team_rating.columns
    assert result.player_rating is not None
    assert not result.defensive_routine_summary.empty
    assert not result.defensive_zone_summary.empty
    assert result.aerial_duel_team_summary is not None
    assert result.aerial_duel_player_summary is not None


def test_run_workflow_routine_clusters_present_when_sklearn_available(events, model):
    pytest.importorskip("sklearn")
    result = run_workflow(events, "corner", model=model, n_clusters=3)
    assert result.routine_clusters is not None
    assert {"cluster", "cluster_label"}.issubset(result.routine_clusters.columns)


def test_run_workflow_aerial_duel_summaries_none_for_non_phase_types(events):
    result = run_workflow(events, "throw_in")
    assert result.aerial_duel_team_summary is None
    assert result.aerial_duel_player_summary is None
    # Defensive routine/zone summaries still apply to every type, though.
    assert not result.defensive_routine_summary.empty


def test_run_workflow_defensive_and_cluster_fields_work_for_every_type(events, model):
    for set_piece_type in ("penalty", "kick_off", "free_kick", "corner", "throw_in", "goal_kick"):
        result = run_workflow(events, set_piece_type, model=model)
        assert isinstance(result.defensive_routine_summary, pd.DataFrame)
        assert isinstance(result.defensive_zone_summary, pd.DataFrame)


def test_run_workflow_penalty_has_no_deliveries_retention_or_second_phase(events):
    result = run_workflow(events, "penalty")
    assert result.deliveries is None
    assert result.retention is None
    assert result.second_phases is None
    assert result.penalty_placement is not None
    assert result.penalty_taker_summary is not None


def test_run_workflow_penalty_placement_only_populated_for_penalty(events):
    result = run_workflow(events, "corner")
    assert result.penalty_placement is None
    assert result.penalty_taker_summary is None


def test_run_workflow_long_throw_fields_only_populated_for_throw_in(events):
    result = run_workflow(events, "throw_in")
    assert result.long_throw_taker_summary is not None
    assert result.long_throw_second_phases is not None

    other = run_workflow(events, "corner")
    assert other.long_throw_taker_summary is None
    assert other.long_throw_second_phases is None


def test_run_workflow_throw_in_has_deliveries_and_retention_but_no_second_phase(events):
    result = run_workflow(events, "throw_in")
    assert result.deliveries is not None
    assert result.retention is not None
    assert result.second_phases is None  # only corner/free_kick get second-phase detection


@pytest.mark.parametrize(
    "set_piece_type", ["penalty", "kick_off", "free_kick", "corner", "throw_in", "goal_kick"]
)
def test_run_workflow_with_model_does_not_crash_for_non_phase_types(events, model, set_piece_type):
    # Regression test: run_workflow forwarded model straight through to
    # set_piece_report regardless of set_piece_type, which raises for
    # anything other than corner/free_kick -- unlike every other
    # model-dependent field in run_workflow, which already no-ops instead
    # of crashing. A caller fitting one model and looping over all six
    # set-piece types should not blow up on the first non-phase type.
    result = run_workflow(events, set_piece_type, model=model)
    assert not result.report.empty or set_piece_type == "penalty"


def test_run_workflow_report_matches_direct_set_piece_report_call(events, model):
    from wa_setpieces.core.report import corner_report

    result = run_workflow(events, "corner", model=model)
    direct = corner_report(events, model=model)
    assert result.report.equals(direct)


def test_run_workflow_team_rating_matches_direct_rating_call(events, model):
    from wa_setpieces.core.rating import team_rating

    result = run_workflow(events, "corner", model=model)
    direct = team_rating(result.report)
    assert result.team_rating.equals(direct)


@pytest.mark.parametrize("set_piece_type", ["corner", "free_kick", "throw_in"])
def test_run_workflow_accepts_season_frames(events, set_piece_type):
    # Regression test: run_workflow on a season-combined frame (what
    # load_matches(type="season") returns) raised in second_phases and
    # retention_detail, which assumed one match. Two copies of the sample
    # match with distinct teams must rate four teams.
    other = events.copy()
    other["contestantId"] = other["contestantId"].astype(str) + "_x"
    combined = pd.concat(
        [events.assign(matchId="m1"), other.assign(matchId="m2")], ignore_index=True
    )
    result = run_workflow(combined, set_piece_type)
    assert result.team_rating["contestantId"].nunique() == 4
    assert result.retention["matchId"].nunique() == 2
    if set_piece_type in ("corner", "free_kick"):
        assert set(result.second_phases["matchId"]) == {"m1", "m2"}
