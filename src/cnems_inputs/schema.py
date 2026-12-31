"""Utilities for schema validation."""

import json
from pathlib import Path

import polars as pl
from pandera.api.checks import Check
from pandera.api.pandas.container import DataFrameSchema
from pandera.io.pandas_io import from_frictionless_schema


def schema_for(datapackage_path: Path, resource_name: str) -> DataFrameSchema:
    """Look up and return the Pandera schema for the specified resource."""
    with datapackage_path.open() as f:
        dpkg = json.load(f)
    lookup = {r["name"]: r for r in dpkg["resources"]}
    matching = lookup.get(resource_name, False)
    if not matching:
        raise ValueError(f"No resource with name '{resource_name}'")
    schema = from_frictionless_schema(matching["schema"])
    for col in schema.columns.values():
        # the default boolean dtype ('bool') is not nullable;
        # rewrite to the nullable one ('boolean')
        if schema.dtypes[col.name].type == "bool":
            col.dtype = "boolean"
    if "foreignKeys" in matching:
        for fk in matching["foreignKeys"]:
            assert len(fk["fields"]) == 1, (
                f"Multi-column foreign keys not yet supported (needed {fk['fields']} for resource {resource_name})"
            )
            reference_name = fk["reference"]["resource"]
            assert reference_name in lookup, (
                f"No resource found with name {reference_name} (seeking foreign key reference for {resource_name})"
            )
            reference_path = datapackage_path.parent / lookup[reference_name]["path"]
            reference_values = (
                pl.scan_csv(reference_path)
                .select(fk["reference"]["fields"])
                .collect()
                .to_series(0)
            )
            schema.columns[fk["fields"][0]].checks.append(
                Check.isin(set(reference_values))
            )
    return schema
