"""Module for transforming and loading the tech property file."""

from importlib.resources import as_file, files
from pathlib import Path

import pandas as pd
import polars as pl

from cnems_inputs.helpers import load


def transform_crosswalk_tech(crosswalk_tech: pl.DataFrame) -> pd.DataFrame:
    """Alter the crosswalk for techs."""
    with as_file(files("cnems_inputs").joinpath("stub_tech_labels.csv")) as labels_file:
        labels = pl.read_csv(labels_file)
    return (
        crosswalk_tech.join(labels, on="tech")
        .with_columns(tech=pl.col("label").str.to_lowercase().str.replace_all(" ", "_"))
        .select(["Technology", "tech"])
    ).to_pandas()


def run_crosswalk_tech(
    crosswalk_tech_path: str,
    output_path: Path,
):
    """E, T, L."""
    crosswalk_tech = transform_crosswalk_tech(
        crosswalk_tech=pl.read_csv(crosswalk_tech_path),
    )
    load(
        crosswalk_tech,
        output_path,
    )


if __name__ == "__main__":
    from typing import TYPE_CHECKING

    if TYPE_CHECKING:
        # NOTE (2026-08-20): outside of type checking context, the Snakemake
        # runtime injects the `snakemake` object, but ruff doesn't know that
        # so it complains about this import
        from snakemake.iocontainers import snakemake  # noqa: TC004

    run_crosswalk_tech(output_path=Path(snakemake.output[0]), **snakemake.input)
