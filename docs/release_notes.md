# cnems-inputs Release Notes

## X.Y.Z (YYYY-MM-DD)

<!-- Copy this section to the top of the file for each new release: fill in the real
version number and date above, and delete whichever subheadings below don't apply.

Agents: don't fill in real content here -- this is a reusable template, not a place to
record actual changes. Add your change to the section for the upcoming/unreleased
version instead: that's the first real, numbered `## X.Y.Z (YYYY-MM-DD)` section below
this one. If it doesn't exist yet, create it (with a placeholder date, or the expected
release date if known) by copying this template immediately below it, same as you
would when cutting an actual release. -->

### What's New?

- Briefly describe the substantial changes to the code in here when you make a PR.
- That way users (and future us) have documentation as to what's going on.
- You can refer to the relevant pull request like this: !1
- Don't hesitate to give shoutouts to folks who contributed, e.g. @cmgosnell
- You can link to issues that were closed like this: #2, #3, #4

### Bug Fixes

- It's good to make a note of any known bugs that are fixed by the release, and refer
    to the relevant issues.

### Known Issues

- It's also good to list any remaining known problems, and link to their issues too.

## 2026.12.0 (YYYY-MM-DD)

### What's New?

- Created a `run-pipeline` GHA so it's easy to generate a fresh copy of the model inputs
    in their production R2 location. See issue #42 and PRs !46, !56
- Added integration test helper `materialize_input` which will use Snakemake to
    materialize an input, while pointing at a test-only Zenodo cache and a
    test-only local R2 instance. See issue #40 and PR !57
- Added a pipeline for `supply_curve.csv` based on pipeline from `BlueSky` samples.
    Updated using pre-processed EIA data from PUDL. See issue #51 and PR !68.
- Enforced datapackage schemas at load time (when files are written to their final
    location). See issue #43 and PR !77.
- Now we use real live input data in our integration tests, and don't need to
    vendor input data; this necessitated replacing `cached_http` with our own
    bespoke `dataset_cache` module. See issue #20 and PR !79.
- Applied schema changes requested by modelers, including: resource names, units,
    column names, and added/dropped resources. See
    issues #86, #88, #85 and PRs !87, !90, !92.
- Added pipeline for `base_load.csv` based on pipeline from `BlueSky` samples.
    Updated using pre-processed EIA data from PUDL and removed weather normalization.
    See issue #50 and PR !12.
- Added pipeline for `capital_cost.csv` and `capital_cost_initial.csv` using NLR ATB
    projected cost performance data. See issue #80 and PR !81.
- Added new pipeline for `ramp_rate.csv`, using CEMS operational characteristics
    as a base. Excludes NG turbine -based techs, as we expect they are poorly
    modeled by the CEMS ramp data. See issue #102 and PR !109.
- Applied steps and string labels/abbreviations to old integer techs.
    See issue #112 and PR !116.

### Bug Fixes

-

### Known Issues

-
