# Data Config

The `properties` directory contains mappings that are used to aggregate the variety
of original data sources into consistent, model ready inputs. If you change the
mappings in these files, you must be sure that they are internally self consistent.

The crosswalk files should be named with the following pattern:
"crosswalk\_{name of attribute}\_{data source}".

The crosswalk files should be structured such that the editable column is the first
one: for example the `tech` column is the level of aggregation that the data inputs
will be generated. The remaining columns in the crosswalk files correspond to columns
in the original data source which are used to associate the original data with a
given `tech` label before aggregating.
