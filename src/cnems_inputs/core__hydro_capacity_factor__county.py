"""Build the county-level input for hydro_capacity_factor."""

from pathlib import Path

import pandas as pd
import polars as pl

from cnems_inputs.helpers import filter_eia_by_report_year, label_seasonal_hydro, load


def transform_hydro_capacity_factor_county(
    out_eia__monthly_generators: pl.DataFrame, settings: dict
) -> pd.DataFrame:
    """Build a county level hydro capacity factor."""
    # this month to season map semi-faithfully corresponds to the integer based seasonal
    # mapping in bluesky. Bluesky did it by day. This data we are working with is monthly
    # do it doesn't cleanly split by months but considering the solstices are at the end
    # of each month, this seemed okay. It also best matched BlueSky outputs.
    month_to_season = {
        1: "winter",
        2: "winter",
        3: "winter",
        4: "spring",
        5: "spring",
        6: "spring",
        7: "summer",
        8: "summer",
        9: "summer",
        10: "autumn",
        11: "autumn",
        12: "autumn",
    }

    gens = filter_eia_by_report_year(
        out_eia__monthly_generators,
        eia_year=settings["eia_year"],
        # only ever use final data here, bc we need the EIA-923 derived values
        # and in PUDL, only the full yearly data has heat rate calculated.
        data_maturity="final",
    )

    gens = (
        gens
        # make a season column based on the report_date
        .with_columns(
            pl.col("report_date")
            .dt.month()
            .replace_strict(month_to_season)
            .alias("season")
        )
        .pipe(label_seasonal_hydro, 1)
        .filter(
            (pl.col("is_hydro_seasonal")) & (pl.col("operational_status") == "existing")
        )
        .group_by(["season", "county_id_fips"])
        .agg(
            # weighted average for capacity_factor calculated in PUDL
            (
                (pl.col("hydro_capacity_factor") * pl.col("capacity_mw")).sum()
                / pl.col("capacity_mw").sum()
            ).alias("hydro_capacity_factor_frac"),
            pl.col("capacity_mw").sum(),
        )
    )
    return gens.to_pandas(use_pyarrow_extension_array=True)


def run_hydro_capacity_factor__county(
    out_eia__monthly_generators_path: str, settings: dict, county_output_path: Path
):
    """E, T, L a county level capacity factor for seasonal varying hydro plants."""
    hydro_capacity_factor_county = transform_hydro_capacity_factor_county(
        out_eia__monthly_generators=pl.read_parquet(out_eia__monthly_generators_path),
        settings=settings,
    )

    load(hydro_capacity_factor_county, county_output_path)


if __name__ == "__main__":
    from typing import TYPE_CHECKING

    if TYPE_CHECKING:
        # NOTE (2026-08-20): outside of type checking context, the Snakemake
        # runtime injects the `snakemake` object, but ruff doesn't know that
        # so it complains about this import
        from snakemake.iocontainers import snakemake  # noqa: TC004

    run_hydro_capacity_factor__county(
        out_eia__monthly_generators_path=snakemake.input[
            "out_eia__monthly_generators_path"
        ],
        settings=snakemake.params["settings"],
        county_output_path=Path(snakemake.output[0]),
    )
