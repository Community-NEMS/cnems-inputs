"""Transformation pipeline for available_capacity.csv.

This step takes the county-level available capacity (FKA: supply curve) and aggregates
it to defined regions. These regions are currently made from a crosswalk coming from the
original BlueSky repository.
"""

from logging import getLogger
from pathlib import Path

import pandas as pd
import polars as pl

from cnems_inputs.helpers import load, tech_steps

# Establish logger
logger = getLogger(__name__)


def aggregate_available_capacity_region(
    available_capacity_county: pl.LazyFrame,
    settings: dict,
    crosswalk_region_lf: pl.LazyFrame,
    tech_lf: pl.LazyFrame,
):
    """Aggregates available capacity from county to user-specified regional level.

    This was create_supplycurve_r from BlueSky.

    Args:
        available_capacity_county : data frame containing available capacity at the county-level
        settings : input settings

    Returns:
        data frame containing available capacity at user-specified regional level
    """
    frame = available_capacity_county.collect().to_pandas()
    # agg the data up to the model region level
    crosswalk_region = (
        crosswalk_region_lf.collect()
        .to_pandas()
        .rename(columns={"FIPS_cnty": "county_id_fips"})
    )
    frame = pd.merge(frame, crosswalk_region, how="left", on=["county_id_fips"])
    assert (missing_regions := frame[frame.region.isna()]).empty, (
        f"We expect there to be no missing regions but found {missing_regions['county_id_fips'].unique()}"
    )
    frame = frame.groupby(by=["tech", "region", "year", "step"], as_index=False).sum()[
        ["region", "tech", "step", "year", "available_capacity_mw"]
    ]

    # create full index to merge to
    index = crosswalk_region.drop(columns=["county_id_fips"]).drop_duplicates()
    crosswalk_steps = tech_steps(tech_lf).collect().to_pandas()
    # TODO: solar, step 2 is suppose to represent distributed generation
    # and/or end-use solar. we're now labeling it as all_solar, but when
    # the solar types get broken out, we'll need to remove this.
    new_row = pd.DataFrame({"tech": ["all_solar"], "step": [2]})
    crosswalk_steps = pd.concat([crosswalk_steps, new_row], ignore_index=True)
    index = pd.merge(index, crosswalk_steps, how="cross")
    index = pd.merge(
        index,
        pd.DataFrame(
            range(settings["first_year"], settings["last_year"] + 1), columns=["year"]
        ),
        how="cross",
    )

    frame = pd.merge(
        index, frame, on=["region", "tech", "step", "year"], how="left"
    ).fillna(0)
    return frame


def run_available_capacity_region(
    available_capacity_county_path: str,
    tech_path: str,
    crosswalk_region_path: str,
    settings: dict,
    regional_output_path: Path,
    datapackage_path: Path,
):
    """E, T, L."""
    available_capacity_regional = aggregate_available_capacity_region(
        available_capacity_county=pl.scan_csv(available_capacity_county_path),
        crosswalk_region_lf=pl.scan_csv(crosswalk_region_path),
        tech_lf=pl.scan_csv(tech_path),
        settings=settings,
    ).assign(notes=None)
    load(
        available_capacity_regional,
        regional_output_path,
        datapackage_path,
        "available_capacity",
    )


if __name__ == "__main__":
    from typing import TYPE_CHECKING

    if TYPE_CHECKING:
        # NOTE (2026-08-20): outside of type checking context, the Snakemake
        # runtime injects the `snakemake` object, but ruff doesn't know that
        # so it complains about this import
        from snakemake.iocontainers import snakemake  # noqa: TC004

    run_available_capacity_region(
        available_capacity_county_path=snakemake.input[
            "available_capacity_county_path"
        ],
        tech_path=snakemake.input["tech_path"],
        crosswalk_region_path=snakemake.input["crosswalk_region_path"],
        settings=snakemake.params["settings"],
        regional_output_path=Path(snakemake.output[0]),
        datapackage_path=Path(snakemake.input["datapackage_path"]),
    )
