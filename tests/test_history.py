"""Multi-year history fields (margins, cash flow, growth) used by the
buffett screen."""
import pandas as pd

import stock_screener as ss

YEARS = pd.to_datetime(["2025-12-31", "2024-12-31", "2023-12-31", "2022-12-31"])


def statements(revenue, profit, fcf):
    income = pd.DataFrame([revenue, profit], index=["Total Revenue", "Net Income"], columns=YEARS)
    cashflow = pd.DataFrame([fcf], index=["Free Cash Flow"], columns=YEARS)
    return income, cashflow


def test_summary_takes_the_worst_year_and_counts_positive_cash_flow():
    got = ss.summarize_history(*statements([100] * 4, [20, 8, 15, 30], [5, -1, 3, 4]))
    assert got["margin_low"] == 8.0
    assert got["fcf_positive_years"] == 3 and got["fcf_years"] == 4


def test_growth_is_per_year_from_oldest_to_newest():
    got = ss.summarize_history(*statements([133.1, 121, 110, 100], [20, 18, 15, -5], [1] * 4))
    assert got["revenue_growth"] == 10.0
    assert got["profit_growth"] is None                  # started from a loss


def test_summary_falls_back_to_operating_revenue():
    income, cashflow = statements([100] * 4, [20] * 4, [1] * 4)
    got = ss.summarize_history(income.rename(index={"Total Revenue": "Operating Revenue"}), cashflow)
    assert got["margin_low"] == 20.0


def test_summary_ignores_blank_years():
    nan = float("nan")
    got = ss.summarize_history(*statements([100, 100, 100, nan], [20, 20, 20, nan], [1, 1, 1, nan]))
    assert got["margin_low"] == 20.0 and got["fcf_years"] == 3
    assert got["revenue_growth"] is None                 # three reports are too few


def test_summary_of_missing_statements():
    got = ss.summarize_history(pd.DataFrame(), pd.DataFrame())
    assert set(got.values()) == {None}


def test_add_history_uses_cache_and_skips_funds(tmp_path, monkeypatch):
    income, cashflow = statements([100] * 4, [20] * 4, [1] * 4)
    asked = []

    class FakeTicker:
        def __init__(self, symbol):
            asked.append(symbol)
            self.income_stmt, self.cashflow = income, cashflow

    monkeypatch.setattr(ss.yf, "Ticker", FakeTicker)
    stocks = [{"ticker": "AAA"}, {"ticker": "ETF", "is_fund": True}]
    assert ss.add_history(stocks, str(tmp_path)) == 0
    assert stocks[0]["margin_low"] == 20.0 and "margin_low" not in stocks[1]

    again = [{"ticker": "AAA"}, {"ticker": "NEW"}]
    assert ss.add_history(again, str(tmp_path), cache_only=True) == 1
    assert again[0]["fcf_positive_years"] == 4 and asked == ["AAA"]


def test_buffett_screen_applies_every_test():
    screen = ss.load_screens()["buffett"]
    conditions = [ss.Condition(c) for c in screen["where"]]
    good = {"market_cap": 5e9, "roe": 25.0, "debt_equity": 30.0, "margin": 18.0,
            "margin_low": 12.0, "fcf_positive_years": 4, "revenue_growth": 8.0,
            "profit_growth": 10.0, "pe": 18.0, "fcf_yield": 5.0}
    failing = [{**good, "roe": 14.0}, {**good, "debt_equity": 60.0}, {**good, "margin_low": 9.0},
               {**good, "fcf_positive_years": 3},
               {**good, "revenue_growth": 2.0}, {**good, "profit_growth": -1.0},
               {**good, "pe": 30.0}, {**good, "fcf_yield": 2.0}]
    assert ss.apply_filters([good, *failing], conditions) == [good]
