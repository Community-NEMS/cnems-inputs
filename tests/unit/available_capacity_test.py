from datetime import date

import polars as pl
import pytest

from cnems_inputs.core__available_capacity__county import find_eia_year


@pytest.fixture
def sample_eia_df() -> pl.DataFrame:
    """Provides a reusable Polars DataFrame for testing."""
    return pl.DataFrame(
        {
            "report_date": [
                date(2023, 6, 1),
                date(2023, 1, 1),
                date(2024, 1, 1),
                date(2025, 12, 1),
                date(2026, 4, 1),
                date(2026, 3, 1),
            ]
        }
    )


def test_find_eia_year_max(sample_eia_df: pl.DataFrame):
    """Test that passing 'max' returns the latest year in the DataFrame."""
    result = find_eia_year(sample_eia_df, eia860m_month="max")
    assert result == 2026


def test_find_eia_year_specific_date(sample_eia_df: pl.DataFrame):
    """Test that passing a specific date returns its corresponding year."""
    result = find_eia_year(sample_eia_df, eia860m_month=date(2023, 1, 1))
    assert result == 2023


def test_value_error_for_non_existent_date(sample_eia_df: pl.DataFrame):
    """Test that passing a value not in the data returns a ValueError."""
    with pytest.raises(ValueError):
        find_eia_year(sample_eia_df, eia860m_month=date(2020, 1, 1))
