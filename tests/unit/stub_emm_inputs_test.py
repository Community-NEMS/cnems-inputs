import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pandas as pd
import pytest

from cnems_inputs.out__emm_inputs import remap_stub_integer_techs, remap_stubs
from cnems_inputs.raw__emm_inputs import extract


def test_extract_emm_inputs(tmp_path: Path) -> None:
    """Test the EMM extraction method by attempting it with a small sample.

    Ensure that the extraction is run, that it put the output in the place we told it to go
    and that the contents of that extracted output are unchanged.
    """
    archive_path = tmp_path / "inputs.zip"
    resource_path = "input/electricity/cem_inputs/SupplyCurve.csv"
    content = b"region,tech\n1,2\n"
    with ZipFile(archive_path, "w") as archive:
        archive.writestr(resource_path, content)

    output_path = tmp_path / "raw/bluesky/available_capacity.csv"
    extract(
        str(archive_path),
        str(output_path),
        resource_path,
    )

    assert output_path.read_bytes() == content


@pytest.fixture(scope="module")
def toy_datapackage(tmp_path_factory):
    """A datapackage with one resource, tech."""
    datapackage_path = tmp_path_factory.mktemp(__name__) / "datapackage.json"
    datapackage_path.write_text(
        json.dumps(
            {
                "resources": [
                    {
                        "name": "tech",  # remap_stubs will only do R-style boolean parsing for the tech resource
                        "schema": {
                            "fields": [
                                {
                                    "name": "out",
                                    "type": "integer",
                                },
                                {
                                    "name": "flag",
                                    "type": "boolean",
                                },
                                {
                                    "name": "missing",
                                    "type": "string",
                                },
                                {
                                    "name": "untouched",
                                    "type": "integer",
                                },
                            ],
                        },
                    },
                ],
            }
        )
    )
    return datapackage_path


def test_remap_stubs(mocker, toy_datapackage):
    """Ensure column names are getting remapped properly in the stub pipeline.

    Covers:
    - Rename
    - Type coercion
    - Column order
    - Missing columns
    """
    mocker.patch(
        # replace mapping file with a stub for testing
        "cnems_inputs.out__emm_inputs.pd.read_csv",
        return_value=pd.DataFrame(
            {
                "resource_name": ["tech"],
                "column_raw": ["raw"],
                "column_out": ["out"],
                "unit_factor": 2,
            }
        ),
    )
    actual = remap_stubs(
        pd.DataFrame({"raw": [1], "untouched": [3], "flag": ["T_flag"]}),
        "tech",  # remap_stubs will only do R-style boolean parsing for the tech resource
        toy_datapackage,
    )
    pd.testing.assert_frame_equal(
        actual,
        pd.DataFrame(
            {
                "out": [2],
                "flag": pd.Series(
                    [True], dtype="boolean"
                ),  # default is bool but bool is not nullable
                "missing": pd.Series([None], dtype="str"),
                "untouched": [3],
            }
        ),
    )


def test_remap_integer_techs(mocker):
    """Ensure integer techs are getting replaced with their string names.

    Includes snake_case conversion check."""
    mock_labels = BytesIO()
    pd.DataFrame({"tech": [1, 2], "label": ["One", "T Wo"]}).to_csv(
        mock_labels, index=False
    )
    mock_labels.seek(0)
    mocker.patch("cnems_inputs.out__emm_inputs.as_file", return_value=mock_labels)
    actual = remap_stub_integer_techs(
        pd.DataFrame({"tech": [2, 2, 1], "idx": [1, 2, 3]})
    )
    pd.testing.assert_frame_equal(
        actual,
        pd.DataFrame(
            {
                "tech": ["t_wo", "t_wo", "one"],
                "idx": [1, 2, 3],
                # the label column is kept by remap_stub_integer_techs
                # and gets dropped in remap_stubs if it is not needed
                "label": ["T Wo", "T Wo", "One"],
            }
        ),
    )
