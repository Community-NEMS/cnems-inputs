configfile: "config/emm_inputs.yaml"

# We want to ensure that all of the files enumerated in the datapackage are definitely
# in the outputs, so look through the datapackage to build up the list of outputs we
# want the snakemake dag to build.
rule emm_inputs:
  input:
    [r2(p) for p in get_published_paths("datapackage.json")],
    r2("datapackage.json"),
    # For validation purposes!
    r2(f"raw/bluesky/available_capacity.csv"),

#####################################################################################
################### Rules for raw assets ############################################
#####################################################################################

pudl_tables = [
  "out_eia930__hourly_operations",
  "core_eia861__yearly_balancing_authority",
  "out_eia861__yearly_balancing_authority_service_territory",
  "out_eia__yearly_generators",
  "core_nrelatb__yearly_projected_cost_performance",
  "out_epacems__yearly_operational_characteristics",
  "core_epa__assn_eia_epacamd"
]
for pudl_table in pudl_tables:
  rule:
    name: f"raw__pudl__{pudl_table}"
    input: pudl(config["general"]["pudl_version"], pudl_table)
    output: r2(f"raw/pudl/{pudl_table}.parquet")
    shell: "cp {input} {output}"

rule raw__bls_consumer_price_index:
  input:
      resolve_dataset("blscpi", "blscpi-2020-2026.zip")
  output:
      r2(f"raw/blscpi/blscpi-2020-2026.json")
  params:
      resource_path="blscpi-2020-2026.json"
  script:
      "src/cnems_inputs/raw__emm_inputs.py"

#####################################################################################
################### Rules for core assets ###########################################
#####################################################################################

rule core__base_load__county:
  input:
    out_eia930__hourly_operations_path=r2("raw/pudl/out_eia930__hourly_operations.parquet"),
    core_eia861__yearly_balancing_authority_path=r2("raw/pudl/core_eia861__yearly_balancing_authority.parquet"),
    out_eia861__yearly_balancing_authority_service_territory_path=r2("raw/pudl/out_eia861__yearly_balancing_authority_service_territory.parquet"),
  output: r2("core/base_load__county.csv"),
  params:
    settings=config["base_load"]
  script:
    "src/cnems_inputs/core__base_load__county.py"

rule core__available_capacity__county:
  input:
    out_eia__yearly_generators_path=r2("raw/pudl/out_eia__yearly_generators.parquet"),
    crosswalk_tech_path=r2("core/crosswalk_tech.csv"),
    crosswalk_status_path=r2(f"raw/bluesky/crosswalk_status.csv"),
    crosswalk_region_path=r2(f"raw/bluesky/crosswalk_region.csv"),
    tech_path=r2(get_published_path_for_resource("datapackage.json", "tech")),
    dg_path=r2(f"raw/bluesky/dgpv_cap.csv"),
    pop_path=r2(f"raw/bluesky/population.csv"),
  output: r2("core/available_capacity__county.csv"),
  params:
    settings = config["general"] | config["core_available_capacity"]
  script:
    "src/cnems_inputs/core__available_capacity__county.py"

rule core__consumer_price_index:
  input:
    raw_bls_cpi_path=r2(f"raw/blscpi/blscpi-2020-2026.json"),
  output: r2("core/consumer_price_index.csv"),
  params:
    settings = config["core_consumer_price_index"] | config["general"]
  script:
    "src/cnems_inputs/core__consumer_price_index.py"

rule core__crosswalk_tech:
  input:
    crosswalk_tech_path=r2(f"raw/bluesky/crosswalk_tech.csv")
  output:
    r2("core/crosswalk_tech.csv")
  script:
    "src/cnems_inputs/core__crosswalk_tech.py"

rule core__ramp_rate__eia_technology:
  input:
    out_epacems__yearly_operational_characteristics_path=r2("raw/pudl/out_epacems__yearly_operational_characteristics.parquet"),
    core_epa__assn_eia_epacamd_path=r2("raw/pudl/core_epa__assn_eia_epacamd.parquet"),
    out_eia__yearly_generators_path=r2("raw/pudl/out_eia__yearly_generators.parquet"),
  output: r2("core/ramp_rate__eia_technology.csv"),
  script:
    "src/cnems_inputs/core__ramp_rate__eia_technology.py"


#####################################################################################
################### Rules for out assets ############################################
#####################################################################################

rule out__available_capacity:
  input:
    r2_all(expand([
      get_published_path_for_resource("datapackage.json", dep)
      for dep in get_validation_dependencies("datapackage.json", "available_capacity")
    ])),
    available_capacity_county_path=r2("core/available_capacity__county.csv"),
    tech_path=r2(get_published_path_for_resource("datapackage.json", "tech")),
    crosswalk_region_path=r2(f"raw/bluesky/crosswalk_region.csv"),
    datapackage_path=r2("datapackage.json")
  output:
    r2(get_published_path_for_resource("datapackage.json", "available_capacity"))
  params:
    settings = config["core_available_capacity"] | config["general"]
  script:
    "src/cnems_inputs/out__available_capacity__region.py"

rule out__ramp_rate:
  input:
    r2_all(expand([
      get_published_path_for_resource("datapackage.json", dep)
      for dep in get_validation_dependencies("datapackage.json", "ramp_rate")
    ])),
    core__ramp_rate__eia_path=r2("core/ramp_rate__eia_technology.csv"),
    crosswalk_tech_path=r2("core/crosswalk_tech.csv"),
    datapackage_path=r2("datapackage.json"),
  output:
    r2(get_published_path_for_resource("datapackage.json", "ramp_rate"))
  params:
    settings = config["ramp_rate"]
  script:
    "src/cnems_inputs/out__ramp_rate.py"

rule out__region:
  input: "src/cnems_inputs/properties/region.csv"
  output: r2(get_published_path_for_resource("datapackage.json", "region"))
  shell: "cp {input} {output}"

rule out__base_load:
  input:
    r2_all(expand([
      get_published_path_for_resource("datapackage.json", dep)
      for dep in get_validation_dependencies("datapackage.json", "base_load")
    ])),
    core__base_load_county_path=r2("core/base_load__county.csv"),
    crosswalk_region_path=r2("raw/bluesky/crosswalk_region.csv"),
    datapackage_path=r2("datapackage.json"),
  output: r2(get_published_path_for_resource("datapackage.json", "base_load"))
  script:
    "src/cnems_inputs/out__base_load__region.py"


rule out__heat_rates:
  input:
    r2_all(expand([
      get_published_path_for_resource("datapackage.json", dep)
      for dep in get_validation_dependencies("datapackage.json", "heat_rates")
    ])),
    out_eia__yearly_generators_path=r2("raw/pudl/out_eia__yearly_generators.parquet"),
    crosswalk_tech_path=r2("core/crosswalk_tech.csv"),
    datapackage_path=r2("datapackage.json"),
  output: r2(get_published_path_for_resource("datapackage.json", "heat_rates"))
  params:
    settings = config["general"]
  script:
    "src/cnems_inputs/out__heat_rates.py"


rule out__tech:
  input:
    tech_path=r2("raw/bluesky/tech.csv"),
    crosswalk_tech_path=r2("core/crosswalk_tech.csv"),
    datapackage_path=r2("datapackage.json"),
  output: r2(get_published_path_for_resource("datapackage.json", "tech"))
  params:
    settings = config["general"]
  script:
    "src/cnems_inputs/out__tech.py"

rule out__capital_cost:
  input:
    r2_all(expand([
      get_published_path_for_resource("datapackage.json", dep)
      # Revisit if capital_cost and capital_cost_initial dependencies diverge
      for dep in get_validation_dependencies("datapackage.json", "capital_cost")
    ])),
    core_nrelatb__yearly_projected_cost_performance_path=r2("raw/pudl/core_nrelatb__yearly_projected_cost_performance.parquet"),
    core_consumer_price_index_path=r2("core/consumer_price_index.csv"),
    crosswalk_tech_path=r2("core/crosswalk_tech.csv"),
    crosswalk_region_path=r2(f"raw/bluesky/crosswalk_region.csv"),
    tech_path=r2(get_published_path_for_resource("datapackage.json", "tech")),
    crosswalk_eia_nlr_tech_types_path="src/cnems_inputs/eia_nlratb_tech_type_crosswalk.csv",
    datapackage_path=r2("datapackage.json"),
  output:
    r2(get_published_path_for_resource("datapackage.json", "capital_cost")),
    r2(get_published_path_for_resource("datapackage.json", "capital_cost_initial"))
  params:
    settings = config["core_capital_cost"] | config["general"]
  script:
    "src/cnems_inputs/out__capital_cost.py"

rule datapackage:
  input: "datapackage.json"
  output: r2("datapackage.json")
  shell: "cp {input} {output}"

# this iterator is super gross but it gives us much more readable yaml for storing a pair of values
for resource_name in config["core_snapshots"]:
    rule:
        name: f"out__{resource_name}"
        input:
            # NOTE 2026-10-02: eventually we might want to have some helper
            # manage these raw/core/etc. paths
            r2(f"raw/bluesky/{resource_name}.csv"),
            r2("datapackage.json"),
            r2_all(expand([
              get_published_path_for_resource("datapackage.json", dep)
              for dep in get_validation_dependencies("datapackage.json", resource_name)
            ]))
        output:
            r2(get_published_path_for_resource("datapackage.json", resource_name))
        params:
            resource_name=resource_name
        script:
            "src/cnems_inputs/out__emm_inputs.py"

# TODO: Move this up to raw when all the merging of PRs happens (!81 & !92)
# Make individual rules for each of the bluesky raw snapshots
#
# This allows the integration/conftest materialize function to request only one file from the the archive, so we can only add the files we need
for resource_name, resource_path in config["raw_bluesky"].items():
    rule:
        name: f"raw__{resource_name}"
        input:
            resolve_dataset("eiabluesky", "eiabluesky-v1-1.zip")
        output:
            r2(f"raw/bluesky/{resource_name}.csv")
        params:
            resource_path=resource_path
        script:
            "src/cnems_inputs/raw__emm_inputs.py"
