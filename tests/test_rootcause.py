"""The root-cause maths on small examples that can be worked out by hand."""
import pandas as pd
import pytest

from app.rootcause import CannotCompare, parse_month, rank_segments, split_change, split_scores


def test_change_splits_exactly_into_orders_and_value():
    # 1 order a day at R$ 100, then 0.8 orders a day at R$ 90.
    parts = split_change(10, 1000, 10, 8, 720, 10)
    assert parts["from_orders"] == pytest.approx(-20)  # 0.2 fewer orders x R$ 100
    assert parts["from_order_value"] == pytest.approx(-8)  # R$ 10 less x 0.8 orders
    assert parts["change"] == pytest.approx(-28)


def test_big_segment_is_not_blamed_for_being_big():
    frame = pd.DataFrame({"segment": ["A", "B"], "before": [600, 400], "after": [360, 360]})
    ranked = rank_segments(frame, 10, 10).set_index("segment")
    assert ranked.loc["A", "excess"] == pytest.approx(-7.2)
    assert ranked.loc["B", "excess"] == pytest.approx(7.2)
    assert ranked["excess"].sum() == pytest.approx(0)
    assert ranked["change"].sum() == pytest.approx(-28)


def test_a_segment_growing_from_nothing_has_no_percentage():
    frame = pd.DataFrame({"segment": ["new", "old"], "before": [0, 100], "after": [50, 100]})
    ranked = rank_segments(frame, 10, 10).set_index("segment")
    assert pd.isna(ranked.loc["new", "change_percent"])


def test_review_score_split():
    # 10% of orders late, then 30%; late orders score 2.0 and on-time ones 4.2.
    parts = split_scores(0.1, 2.0, 4.2, 0.3, 2.0, 4.2)
    assert parts["score"] == (pytest.approx(3.98), pytest.approx(3.54))
    assert parts["from_more_late"] == pytest.approx(-0.44)
    assert parts["from_scores"] == pytest.approx(0)


@pytest.mark.parametrize("text", ["2016-12", "2018-09", "2020-03", "March", "2018-13", "2018-03'; DROP"])
def test_months_outside_the_data_are_refused(text):
    with pytest.raises(CannotCompare):
        parse_month(text)
