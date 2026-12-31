"""Transform the EMM input files from the archived input bundle to adhere to the datapackage schema."""

from importlib.resources import as_file, files
from pathlib import Path

import pandas as pd

from cnems_inputs.helpers import load
from cnems_inputs.schema import schema_for


def remap_stubs(
    raw_input_df: pd.DataFrame,
    resource_name: str,
    datapackage_path: Path,
):
    """Remap columns from raw BlueSky sources to datapackage schema."""
    # rename columns
    with as_file(files("cnems_inputs").joinpath("stub_mapping.csv")) as mappings_file:
        mappings = pd.read_csv(mappings_file)
    remap_input = mappings.loc[mappings.resource_name == resource_name]
    if remap_input.empty:
        out_df = raw_input_df
    else:
        out_df = raw_input_df.rename(
            columns={r["column_raw"]: r["column_out"] for r in remap_input.to_records()}
        )
        out_df = out_df.assign(
            **{
                r["column_out"]: (out_df[r["column_out"]] * r["unit_factor"])
                for r in remap_input.to_records()
            }
        )
    # we do this before filling in any missing columns, to avoid accidental collisions
    # on columns that aren't there in the stub but are in the labels file
    if "tech" in out_df.columns:
        out_df = remap_stub_integer_techs(out_df)

    # add new columns
    schema = schema_for(datapackage_path, resource_name)
    missing_columns = [c for c in schema.columns if c not in out_df.columns]
    out_df[missing_columns] = pd.NA

    # coerce types
    for c, dtype in schema.dtypes.items():
        # # TODO: Can we delete this if we are checking in tech.csv?
        # if (
        #     resource_name == "tech"
        #     and dtype.type == "boolean"
        #     and out_df.dtypes[c] != "boolean"
        # ):
        #     # the reference file for tech.csv uses R-style boolean encoding, which counts any
        #     # string starting T_ as TRUE and empty as FALSE. dtype.coerce() needs a boolean-
        #     # like, not a string, so we have to manually convert it here.
        #     out_df[c] = out_df[c].str.startswith("T_")
        out_df[c] = dtype.coerce(out_df[c])

    # correct column order
    return out_df[list(schema.dtypes)]


def remap_stub_integer_techs(df: pd.DataFrame) -> pd.DataFrame:
    """Convert integer techs to snake_case_labels."""
    # TODO: bring this file reader out into the snakemake file
    with as_file(
        files("cnems_inputs").joinpath("properties", "crosswalk_tech_bluesky.csv")
    ) as labels_file:
        labels = pd.read_csv(
            labels_file, dtype={"tech_bluesky": "string", "tech": "string"}
        )
    df = (
        df.rename(columns={"tech": "tech_bluesky"})
        .astype({"tech_bluesky": "int"})
        .astype({"tech_bluesky": "string"})
        .merge(labels, on="tech_bluesky", how="left")
    )
    assert (null_techs := df.tech.notna()).any(), (
        f"Expected all records to have a reassigned tech, but found:\n{df[null_techs]}\n\n"
        "You must ensure all values are present in properties/crosswalk_tech_bluesky.csv"
    )
    return df.drop(columns=["tech_bluesky"])


def run_emm_inputs(
    raw_input_path: Path, output_path: Path, datapackage_path: Path, resource_name: str
):
    """E, T, L."""
    load(
        transformed=remap_stubs(
            raw_input_df=pd.read_csv(raw_input_path),
            resource_name=resource_name,
            datapackage_path=datapackage_path,
        ),
        output_path=output_path,
        datapackage_path=datapackage_path,
        resource_name=resource_name,
    )


if __name__ == "__main__":
    from typing import TYPE_CHECKING

    if TYPE_CHECKING:
        # Snakemake injects this object on execution, ruff doesn't know
        from snakemake.iocontainers import snakemake  # noqa: TC004

    run_emm_inputs(
        raw_input_path=Path(snakemake.input[0]),
        output_path=Path(snakemake.output[0]),
        datapackage_path=Path(snakemake.input[1]),
        resource_name=snakemake.params["resource_name"],
    )
