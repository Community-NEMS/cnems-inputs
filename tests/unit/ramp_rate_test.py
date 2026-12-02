import polars as pl

from cnems_inputs.out__ramp_rate import transform_ramp_rate


def test_exclude_techs():
    """Ensure excluded techs don't show up in the final df."""
    result = transform_ramp_rate(
        core__ramp_rate__eia=pl.DataFrame(
            {
                "technology_description_eia": ["eia_keep", "eia_discard"],
                "ramp_rate_frac_per_hr_sum": [0, 0],  # not used
                "capacity_mw_sum": [1, 1],  # not used
                "count": [1, 1],  # not used
            }
        ),
        crosswalk_tech=pl.DataFrame(
            [
                {"Technology": "eia_keep", "tech": "keep"},
                {"Technology": "eia_discard", "tech": "discard"},
            ]
        ),
        settings={"exclude_techs": ["discard"]},
    )
    assert "keep" in result["tech"]
    assert "discard" not in result["tech"]
