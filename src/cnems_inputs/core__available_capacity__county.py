"""Transformation pipeline for available_capacity_county.csv.

Build county-level capacity projections based on EIA-860 data.
This module is a re-implementation of a portion of code from
BlueSky/sample/electricity_data_pipeline/src/runner.py
"""

from datetime import date
from logging import getLogger
from pathlib import Path
from typing import Literal, cast

import pandas as pd
import polars as pl

from cnems_inputs.helpers import (
    filter_eia_by_report_date,
    label_seasonal_hydro,
    load,
    merge_tech_label_on_technology_description,
    tech_steps,
)

# TODO: really setup logging #73
# Establish logger
logger = getLogger(__name__)


def calc_pop_crosswalk_region(
    crosswalk_region: pd.DataFrame, pop: pd.DataFrame, settings
) -> pd.DataFrame:
    """Calculate regional population share.

    Maps user-defined region to county and calculates fraction of user-defined region
    population in each county.

    Copied from BlueSky/sample/electricity_data_pipeline/src/runner.py

    Args:
        crosswalk_region: pd.DataFrame
            crosswalk of county and user-defined region
        pop: pd.DataFrame
            population by county FIPS and year
        settings: input settings

    Returns:
    -------
    pd.DataFrame
        data frame which contains user-defined region/county mapping and the fraction of the user-defined region population in each county
    """
    # calc_pop_crosswalk_region -- read in county population for population_year and combine w/ regional crosswalk
    population_year = settings["population_year"]
    pop = pop[pop["year"] == population_year]
    pop = pop.drop(columns=["year"])
    pop = (
        pd.merge(crosswalk_region, pop, how="right", on=["county_id_fips"])
        .dropna()
        .reset_index(drop=True)
    )

    # calc_pop_crosswalk_region -- account for multiple regions being assigned to one county, split up pop equally
    cnty_cnt = (
        pop[["county_id_fips", "population"]]
        .copy()
        .rename(columns={"population": "count"})
    )
    cnty_cnt = cnty_cnt.groupby(by=["county_id_fips"], as_index=False).count()
    pop = pd.merge(pop, cnty_cnt, how="left", on=["county_id_fips"])
    pop["population"] = pop["population"] / pop["count"]
    pop = pop.drop(columns=["count"])
    logger.info(f"calc_pop_crosswalk_region: {pop.columns}")

    # calc_pop_crosswalk_region -- get crosswalk_region id column name for groupby
    # TODO: Remove when we validate inputs #74
    region_column_name = list(crosswalk_region.columns)[-1]
    logger.info(f"calc_pop_crosswalk_region: {region_column_name}")

    # calc_pop_crosswalk_region -- calculate the regional population
    reg_pop = (
        pop[[region_column_name, "population"]]
        .groupby(by=[region_column_name], as_index=False)
        .sum()
    )
    reg_pop = reg_pop.rename(columns={"population": "reg_pop"})
    logger.info(f"calc_pop_crosswalk_region: {reg_pop.columns}")

    # calc_pop_crosswalk_region -- calculate regional share
    pop = pd.merge(pop, reg_pop, how="left", on=[region_column_name])
    pop["pop_share"] = pop["population"] / pop["reg_pop"]
    pop = pop.drop(columns=["population", "reg_pop"])

    return pop


def get_names(df: pd.DataFrame, pop: pd.DataFrame):
    """Pull column names: region name, data value name, and groupby names.

    Copied from BlueSky/sample/electricity_data_pipeline/src/runner.py

    TODO: Remove this when we implement validation of inputs #74.

    Args:
        df: data frame containing data by user-defined region
        pop: data frame containing population by county

    Returns:
        tuple: where [0] is type str: user-defined region column name, where [1] is
            type str: data column name, and where [2] is type list (or str): column
            names to group by
    """
    # get col names
    region_column_name = next(
        item
        for item in list(pop.columns)
        if item not in ["county_id_fips", "pop_share"]
    )
    data_column_name = list(df.columns)[-1]
    groupby_cols = [
        item
        for item in list(df.columns)
        if item not in [region_column_name, data_column_name]
    ]
    logger.info(f"get_names: {region_column_name}")
    logger.info(f"get_names: {data_column_name}")

    return region_column_name, data_column_name, groupby_cols


def sum_data_cnty(df: pd.DataFrame, pop: pd.DataFrame) -> pd.DataFrame:
    """Calculate population-weighted data by county.

    Copied from BlueSky/sample/electricity_data_pipeline/src/runner.py

    Args:
        df: data frame containing data by user-defined region
        pop: data frame containing population by county

    Returns:
        data frame containing population-weighted data by county
    """
    # sum_data_cnty -- get col names
    region_column_name, data_column_name, groupby_cols = get_names(df, pop)

    # sum_data_cnty -- merge data with county pop and regional pop data, determine county share
    df = pd.merge(pop, df, how="right", on=[region_column_name])
    df[data_column_name] = df[data_column_name] * df["pop_share"]

    # sum_data_cnty -- calculate total data for each county
    df = df.drop(columns=[region_column_name, "pop_share"])
    df = df.groupby(by=["county_id_fips"] + groupby_cols, as_index=False)[
        [data_column_name]
    ].sum()
    df["county_id_fips"] = df["county_id_fips"].astype(pd.Int64Dtype())

    return df


def prep_eia860m(
    out_eia__yearly_generators: pl.DataFrame, eia860m_month: Literal["max"] | date
) -> pl.DataFrame:
    """Prep the PUDL table for the C-NEMS.

    Args:
        eia860m_month: If month is max, this will default to grabbing the most recent
            month available.
    """
    eia860m = (
        filter_eia_by_report_date(
            out_eia__yearly_generators, eia860m_month, data_maturity=None
        )
        .with_columns(
            pl.col("generator_operating_date").dt.year().alias("Operating Year"),
            pl.col("planned_generator_retirement_date")
            .dt.year()
            .alias("Planned Retirement Year"),
        )
        .pipe(label_seasonal_hydro)
        .rename(
            {
                "county_id_fips": "county_id_fips",
            }
        )
    )
    cols_to_keep = [
        "plant_id_eia",
        "generator_id",
        "state",
        "county",
        "summer_capacity_mw",
        "technology_description",
        "is_hydro_seasonal",
        "operational_status_code",
        "Operating Year",
        "Planned Retirement Year",
        "county_id_fips",
    ]
    return eia860m.select(cols_to_keep)


def find_eia_year(df: pl.DataFrame, eia860m_month: Literal["max"] | date) -> int:
    """Find the EIA year associated with the settings input of eia860m_month."""
    if eia860m_month == "max":
        eia_year = df["report_date"].dt.year().max()
    else:
        try:
            eia_year = (
                df.filter(pl.col("report_date") == eia860m_month)
                .select(pl.col("report_date").dt.year())
                .unique()
                .item()
            )
        except ValueError as err:
            min_date = str(df["report_date"].min())
            max_date = str(df["report_date"].max())
            raise ValueError(
                "The eia860m_month in emm_inputs.yml are not found in the input data. "
                f"Select a date between {min_date=} and {max_date=}"
            ) from err
    # make sure lint-pyrefly will know for sure this is an int
    return cast(int, eia_year)


def transform_available_capacity_county(
    out_eia__yearly_generators: pl.DataFrame,
    crosswalk_tech_lf: pl.LazyFrame,
    crosswalk_status_lf: pl.LazyFrame,
    tech_lf: pl.LazyFrame,
    crosswalk_region_lf: pl.LazyFrame,
    dg_lf: pl.LazyFrame,
    pop_lf: pl.LazyFrame,
    settings: dict,
) -> pd.DataFrame:
    """Build the available capacity output.

    Built mostly from:
    BlueSky/sample/electricity_data_pipeline/src/runner.py::create_supplycurve_cnty
    """
    eia_year = find_eia_year(out_eia__yearly_generators, settings["eia860m_month"])
    eia860m = prep_eia860m(out_eia__yearly_generators, settings["eia860m_month"])
    crosswalk_tech = crosswalk_tech_lf.collect()
    crosswalk_status = crosswalk_status_lf.collect().to_pandas()
    crosswalk_steps = (
        tech_steps(tech_lf)
        .with_columns(pl.col("step").n_unique().over("tech").alias("count"))
        .collect()
        .to_pandas()
        .astype({"step": pd.Int64Dtype()})
    )
    crosswalk_region = (
        crosswalk_region_lf.collect()
        .to_pandas()
        .rename(columns={"FIPS_cnty": "county_id_fips"})
    )
    dg = dg_lf.collect().to_pandas()
    pop = pop_lf.collect().to_pandas().rename(columns={"FIPS_cnty": "county_id_fips"})

    df = merge_tech_label_on_technology_description(eia860m, crosswalk_tech).to_pandas()

    # create_supplycurve_cnty -- create an ID column
    df = df.dropna(subset=["plant_id_eia"]).copy()
    df["plant_id_eia"] = df["plant_id_eia"].astype(pd.Int64Dtype())
    df["ID"] = df["plant_id_eia"].astype(str) + "_" + df["generator_id"].astype(str)

    # Check if we are missing too many county fips ids before dropping nulls.
    missing_fips = df.loc[
        df.county_id_fips.isna()
        & df["state"].notna()
        & df["county"].notna()
        & (df["county"].str.lower() != "not in file")
    ]
    assert missing_fips.empty, (
        f"We expect next to no records should not have a fips code and we found {len(missing_fips)}:"
        f"\n\n {missing_fips[['plant_id_eia', 'state', 'county']]}"
    )
    df = df.dropna(subset=["county_id_fips"])
    df["county_id_fips"] = df["county_id_fips"].astype(pd.Int64Dtype())

    # Extract just the code from inside parenthesis within the longer description of
    # a status. Ex: (OP) Operating
    crosswalk_status["operational_status_code"] = crosswalk_status[
        "Status"
    ].str.extract(r"\((.*?)\)")
    df = pd.merge(df, crosswalk_status, how="left", on=["operational_status_code"])
    missing_codes = df[
        # if keep is null, then there was no corresponding code from crosswalk_status
        df["Keep"].isna()
        # also remove RE because those are the retired guys
        & (df["operational_status_code"] != "RE")
    ]
    # ensure there are only a few and those few all have null operational_status_code
    assert (len(missing_codes) <= 8) & missing_codes[
        "operational_status_code"
    ].isna().all(), (
        "We expect the operational_status_code in the status crosswalk to cover all the codes in "
        "the EIA data, but found:\n\n"
        f"{missing_codes['operational_status_code'].value_counts(dropna=False)}\n\n"
        f"{missing_codes}"
    )
    df = df[df["Keep"] == 1].drop(columns=["operational_status_code"])

    # create_supplycurve_cnty -- clean up columns
    drop = [
        "plant_id_eia",
        "generator_id",
        "technology_description",
        "state",
        "county",
        "Status",
        "Keep",
    ]
    rename = {
        "Operating Year": "year",
        "Planned Retirement Year": "Ret_Year",
    }
    df = df.drop(columns=drop).rename(columns=rename)

    # create_supplycurve_cnty -- keep only online years relevant to the model
    df.loc[df["year"] < settings["first_year"], "year"] = settings["first_year"]
    df["year"] = df["year"].astype(pd.Int64Dtype())

    df.loc[df["year"] > settings["last_year"], "Drop"] = 1
    df = df[df["Drop"] != 1].drop(columns=["Drop"])

    # create_supplycurve_cnty -- keep only retirement years relevant to the model
    df.loc[df["Ret_Year"] == " ", "Ret_Year"] = 9999
    df.loc[df["Ret_Year"].isna(), "Ret_Year"] = 9999
    df.loc[df["Ret_Year"] > settings["last_year"], "Ret_Year"] = 9999
    # move the retirement dates forward to the first_year to cover the case where the
    # "first_year" is after the timestamp of the data file. Else, retirements that are
    # between the datafile year and the first year will be missed and we will have
    # erroneous high capacity.
    df.loc[
        (df["Ret_Year"] < settings["first_year"]) & (df["Ret_Year"] > eia_year),
        "Ret_Year",
    ] = settings["first_year"]

    df["Ret_Year"] = df["Ret_Year"].astype(pd.Int64Dtype())

    # create_supplycurve_cnty -- remove rows with missing capacity data
    df.loc[df["summer_capacity_mw"] == " ", "summer_capacity_mw"] = 0
    df.loc[df["summer_capacity_mw"].isna(), "summer_capacity_mw"] = 0

    # create_supplycurve_cnty -- group data by technology/county/year/retirement year
    df = df.drop(columns=["ID"])
    df = df.groupby(
        by=["tech", "county_id_fips", "year", "Ret_Year"], as_index=False
    ).sum()

    index = pd.merge(
        crosswalk_region,
        pd.DataFrame(crosswalk_tech["tech"].unique(), columns=["tech"]),
        how="cross",
    )
    index = pd.merge(
        index,
        pd.DataFrame(
            range(settings["first_year"], settings["last_year"] + 1), columns=["year"]
        ),
        how="cross",
    )
    # create_supplycurve_cnty -- add online capacity for each county/technology/year
    online = df.drop(columns=["Ret_Year"])
    online = online.groupby(by=["tech", "county_id_fips", "year"], as_index=False).sum()
    frame = pd.merge(index, online, how="left", on=["county_id_fips", "tech", "year"])

    # create_supplycurve_cnty -- add planned retirement capacity for each county/technology/year
    offline = df.drop(columns=["year"])
    offline = offline.groupby(
        by=["tech", "county_id_fips", "Ret_Year"], as_index=False
    ).sum()
    offline = offline.rename(
        columns={"summer_capacity_mw": "Ret_Capacity", "Ret_Year": "year"}
    )
    frame = pd.merge(frame, offline, how="left", on=["county_id_fips", "tech", "year"])
    frame = frame.fillna(0)

    # create_supplycurve_cnty -- calculate the cumulative sum of the capacities minus retirements
    frame = frame.set_index(["tech", "county_id_fips", "year"])
    frame["Cap_Cum"] = frame.groupby(by=["tech", "county_id_fips"])[
        "summer_capacity_mw"
    ].cumsum()
    frame["Ret_Cap_Cum"] = frame.groupby(by=["tech", "county_id_fips"])[
        "Ret_Capacity"
    ].cumsum()
    frame = frame.reset_index()
    frame = frame[frame["Cap_Cum"] != 0]
    frame["available_capacity_mw"] = frame["Cap_Cum"] - frame["Ret_Cap_Cum"]
    frame = frame.drop(
        columns=["summer_capacity_mw", "Ret_Capacity", "Cap_Cum", "Ret_Cap_Cum"]
    )

    frame = pd.merge(frame, crosswalk_steps, how="right", on=["tech"]).fillna(0)
    frame["available_capacity_mw"] = (
        frame["available_capacity_mw"] / frame["count"]
    ).apply(lambda x: round(x, 2))
    frame = frame[["county_id_fips", "tech", "step", "year", "available_capacity_mw"]]
    frame = frame[frame["year"] > 0]

    # create_supplycurve_cnty -- add DGPV capacity
    pop = calc_pop_crosswalk_region(crosswalk_region, pop, settings)

    dg = sum_data_cnty(dg, pop)
    frame = pd.concat([frame, dg]).astype(
        {
            "county_id_fips": pd.Int64Dtype(),
            "tech": pd.StringDtype(),
            "step": pd.Int64Dtype(),
            "year": pd.Int64Dtype(),
            "available_capacity_mw": pd.Float64Dtype(),
        }
    )
    return frame


def run_available_capacity_county(
    crosswalk_tech_path: str,
    crosswalk_status_path: str,
    tech_path: str,
    crosswalk_region_path: str,
    dg_path: str,
    pop_path: str,
    settings: dict,
    out_eia__yearly_generators_path: str,
    county_output_path: Path,
):
    """E, T, L."""
    available_capacity_county = transform_available_capacity_county(
        out_eia__yearly_generators=pl.read_parquet(out_eia__yearly_generators_path),
        crosswalk_tech_lf=pl.scan_csv(crosswalk_tech_path),
        crosswalk_status_lf=pl.scan_csv(crosswalk_status_path),
        crosswalk_region_lf=pl.scan_csv(crosswalk_region_path),
        tech_lf=pl.scan_csv(tech_path),
        dg_lf=pl.scan_csv(dg_path),
        pop_lf=pl.scan_csv(pop_path),
        settings=settings,
    )
    load(available_capacity_county, county_output_path)


if __name__ == "__main__":
    from typing import TYPE_CHECKING

    if TYPE_CHECKING:
        # NOTE (2026-08-20): outside of type checking context, the Snakemake
        # runtime injects the `snakemake` object, but ruff doesn't know that
        # so it complains about this import
        from snakemake.iocontainers import snakemake  # noqa: TC004

    run_available_capacity_county(
        out_eia__yearly_generators_path=snakemake.input[
            "out_eia__yearly_generators_path"
        ],
        crosswalk_tech_path=snakemake.input["crosswalk_tech_path"],
        crosswalk_status_path=snakemake.input["crosswalk_status_path"],
        crosswalk_region_path=snakemake.input["crosswalk_region_path"],
        tech_path=snakemake.input["tech_path"],
        dg_path=snakemake.input["dg_path"],
        pop_path=snakemake.input["pop_path"],
        settings=snakemake.params["settings"],
        county_output_path=Path(snakemake.output[0]),
    )
