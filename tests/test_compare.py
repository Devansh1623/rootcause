"""The rule that decides whether an answer counts as correct."""
import pandas as pd

from evaluation.compare import results_match


def table(**columns):
    return pd.DataFrame(columns)


def test_names_extra_columns_and_row_order_are_ignored():
    gold = table(a=[10.0, 20.0])
    assert results_match(gold, table(month=["2018-02", "2018-01"], revenue=[20, 10]))


def test_row_order_matters_for_a_ranking():
    gold = table(state=["SP", "RJ"])
    assert results_match(gold, table(s=["SP", "RJ"]), ordered=True)
    assert not results_match(gold, table(s=["RJ", "SP"]), ordered=True)


def test_rounding_is_accepted_but_a_wrong_figure_is_not():
    gold = table(score=[4.086421])
    assert results_match(gold, table(x=[4.09]))
    assert results_match(gold, table(x=[4.1]))
    assert not results_match(gold, table(x=[4.0]))
    assert not results_match(table(n=[96096]), table(n=[99441]))


def test_a_wrong_number_of_rows_or_columns_fails():
    assert not results_match(table(n=[1, 2]), table(n=[1]))
    assert not results_match(table(a=["x"], b=[1]), table(a=["x"]))


def test_each_value_must_stay_with_its_own_row():
    gold = table(state=["SP", "RJ"], orders=[5, 3])
    assert not results_match(gold, table(state=["SP", "RJ"], orders=[3, 5]))
    assert results_match(gold, table(orders=[3, 5], state=["RJ", "SP"]))


def test_a_month_may_be_a_date_or_text():
    gold = table(month=["2018-01"])
    assert results_match(gold, table(month=[pd.Timestamp("2018-01-01")]))


def test_a_number_written_as_text_is_the_same_number():
    assert results_match(table(hour=[16.0]), table(hour=["16"]))
    assert not results_match(table(hour=[16.0]), table(hour=["15"]))
