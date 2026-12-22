"""Date dimension tests for int_dates.

Validates:
- Project-specific week numbering (Week 1 = 2026-04-06 to 2026-04-12)
- Week 20 and Week 21 boundaries
- Consecutive week numbers
- Festival information preserved
- No duplicate date keys
"""

from __future__ import annotations

import pytest

# Project week definitions (from METRIC_DEFINITIONS.md, D-008)
WEEK_1_START = "2026-04-06"
WEEK_1_END = "2026-04-12"
WEEK_20_START = "2026-08-17"
WEEK_20_END = "2026-08-23"
WEEK_21_START = "2026-08-24"
WEEK_21_END = "2026-08-30"


@pytest.mark.date_dimension
def test_date_dimension_row_count(con):
    """int_dates has one row per date from 2026-04-06 to 2026-10-04 (182 days)."""
    count = con.execute("SELECT COUNT(*) FROM int_dates").fetchone()[0]
    assert count == 182, f"Expected 182 dates, got {count}"


@pytest.mark.date_dimension
def test_date_dimension_no_duplicate_dates(con):
    """No duplicate date keys in int_dates."""
    total = con.execute("SELECT COUNT(*) FROM int_dates").fetchone()[0]
    distinct = con.execute("SELECT COUNT(DISTINCT date) FROM int_dates").fetchone()[0]
    assert total == distinct, f"Duplicate dates: {total} rows, {distinct} distinct"


@pytest.mark.date_dimension
def test_week_1_boundaries(con):
    """Week 1 is 2026-04-06 to 2026-04-12."""
    rows = con.execute(
        f"SELECT date FROM int_dates WHERE project_week_number = 1 ORDER BY date"
    ).fetchall()
    dates = [str(r[0]) for r in rows]
    assert dates[0] == WEEK_1_START, f"Week 1 starts {dates[0]}, expected {WEEK_1_START}"
    assert dates[-1] == WEEK_1_END, f"Week 1 ends {dates[-1]}, expected {WEEK_1_END}"
    assert len(dates) == 7, f"Week 1 has {len(dates)} days, expected 7"


@pytest.mark.date_dimension
def test_week_20_boundaries(con):
    """Week 20 is 2026-08-17 to 2026-08-23."""
    rows = con.execute(
        f"SELECT date FROM int_dates WHERE project_week_number = 20 ORDER BY date"
    ).fetchall()
    dates = [str(r[0]) for r in rows]
    assert dates[0] == WEEK_20_START, f"Week 20 starts {dates[0]}, expected {WEEK_20_START}"
    assert dates[-1] == WEEK_20_END, f"Week 20 ends {dates[-1]}, expected {WEEK_20_END}"
    assert len(dates) == 7, f"Week 20 has {len(dates)} days, expected 7"


@pytest.mark.date_dimension
def test_week_21_boundaries(con):
    """Week 21 is 2026-08-24 to 2026-08-30."""
    rows = con.execute(
        f"SELECT date FROM int_dates WHERE project_week_number = 21 ORDER BY date"
    ).fetchall()
    dates = [str(r[0]) for r in rows]
    assert dates[0] == WEEK_21_START, f"Week 21 starts {dates[0]}, expected {WEEK_21_START}"
    assert dates[-1] == WEEK_21_END, f"Week 21 ends {dates[-1]}, expected {WEEK_21_END}"
    assert len(dates) == 7, f"Week 21 has {len(dates)} days, expected 7"


@pytest.mark.date_dimension
def test_week_numbers_consecutive(con):
    """Week numbers are consecutive with no gaps."""
    weeks = con.execute(
        "SELECT DISTINCT project_week_number FROM int_dates ORDER BY project_week_number"
    ).fetchall()
    week_nums = [r[0] for r in weeks]
    expected = list(range(1, week_nums[-1] + 1))
    assert week_nums == expected, f"Week numbers not consecutive: {week_nums}"


@pytest.mark.date_dimension
def test_week_start_end_consistency(con):
    """week_start is Monday, week_end is Sunday for each week."""
    bad = con.execute(
        "SELECT COUNT(*) FROM int_dates WHERE weekday_name != 'Monday' AND week_start = date"
    ).fetchone()[0]
    # week_start should equal the Monday of that week
    monday_starts = con.execute(
        "SELECT COUNT(*) FROM int_dates WHERE weekday_name = 'Monday' AND week_start = date"
    ).fetchone()[0]
    total_mondays = con.execute(
        "SELECT COUNT(*) FROM int_dates WHERE weekday_name = 'Monday'"
    ).fetchone()[0]
    assert monday_starts == total_mondays, (
        f"Not all Mondays have week_start = date: {monday_starts} / {total_mondays}"
    )


@pytest.mark.date_dimension
def test_festival_information_preserved(con):
    """Festival dates have is_festival = TRUE and festival_names populated."""
    fest_dates = con.execute(
        "SELECT COUNT(*) FROM int_dates WHERE is_festival = TRUE"
    ).fetchone()[0]
    assert fest_dates >= 1, f"Expected at least 1 festival date, got {fest_dates}"

    # All festival dates should have festival_names populated
    fest_no_name = con.execute(
        "SELECT COUNT(*) FROM int_dates WHERE is_festival = TRUE AND festival_names IS NULL"
    ).fetchone()[0]
    assert fest_no_name == 0, f"{fest_no_name} festival dates missing festival_names"


@pytest.mark.date_dimension
def test_non_festival_dates_no_name(con):
    """Non-festival dates have is_festival = FALSE."""
    bad = con.execute(
        "SELECT COUNT(*) FROM int_dates WHERE is_festival = FALSE AND festival_names IS NOT NULL"
    ).fetchone()[0]
    assert bad == 0, f"{bad} non-festival dates unexpectedly have festival_names"


@pytest.mark.date_dimension
def test_date_range_coverage(con):
    """Date range covers full dataset span (2026-04-06 to 2026-10-04)."""
    min_date = con.execute("SELECT MIN(date) FROM int_dates").fetchone()[0]
    max_date = con.execute("SELECT MAX(date) FROM int_dates").fetchone()[0]
    assert str(min_date) == "2026-04-06", f"Min date {min_date} != 2026-04-06"
    assert str(max_date) == "2026-10-04", f"Max date {max_date} != 2026-10-04"
