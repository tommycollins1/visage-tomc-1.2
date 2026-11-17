"""
-------------------------------------------------------------------------------
Title: "paths_cfg"
Description: "Single source of truth for every filesystem path used across
    ViSAGE 1.2 (data inputs, archive, external/reference data, boundaries,
    outputs). Renamed from main_cfg.py - this file is paths only; model
    parameters (visits per person, lambda, beta, etc.) live in params_cfg.py."
Created: 11/08/2026
Author: tommycollins1 (trc207)
Notes:
    input:
    output:
-------------------------------------------------------------------------------
"""
from __future__ import annotations

from pathlib import Path
from typing import Final

# =============================================================================
# ROOTS + COMMON DIRECTORIES (searchable path segments)
# =============================================================================

ROOT: Final[Path] = Path(__file__).resolve().parent

DATA: Final[Path] = ROOT / "data"
REPORTS: Final[Path] = ROOT / "reports"
NOTEBOOKS: Final[Path] = ROOT / "notebooks"

# contextily basemap tile cache - reused across runs so repeated dev
# iteration doesn't keep re-fetching the same tiles from the map provider
# (contributed to hitting rate limits/blocks - see CHANGELOG 2026-08-26).
TILE_CACHE: Final[Path] = ROOT / ".tile_cache"

# Data subfolders. See data/_archive - superseded v1.1-era files kept for
# reference (not deleted, just not part of the active pipeline).
DATA_ARCHIVE: Final[Path] = DATA / "_archive"
DATA_EXTERNAL: Final[Path] = DATA / "external"
DATA_BOUNDARIES: Final[Path] = DATA / "boundaries"

# =============================================================================
# ACTIVE MODEL INPUTS (current, in-use dataset)
# =============================================================================

SYNTHETIC_ORIGINS: Final[Path] = DATA / "all_synthetic_pop_origin.csv"

# Access-point-level union of AGI/SSSI/SAC greenspace sites: one row per
# access point (2,926), has_agi/has_sac/has_sssi boolean columns for
# designation overlap (fixed 2026-08-12 - previously a site with multiple
# designations appeared as separate duplicate rows). Still multiple rows
# per site_id (458 sites) by design - see CHANGELOG for the plan to
# reduce this to one distance-per-site via nearest-access-point selection
# at distance-matrix build time, not by deleting rows here.
GREENSPACE_DESTINATIONS: Final[Path] = DATA / "all_site_cat_access_union.csv"

# GREENSPACE_POLYGONS: Final[Path] = DATA / 'ox_greenspace_union.gpkg'
GREENSPACE_POLYGONS: Final[Path] = DATA / 'all_greenspace_union.gpkg'

MODE = 'drive'

GET_NETWORK_ENGLAND_OSRM: Final[Path] = (
    DATA / "get_network_england_osrm" / MODE
)

DISTANCES_FINAL: Final[Path] = (GET_NETWORK_ENGLAND_OSRM /
                                "distances_final.parquet")

DISTANCES_PER_SITE: Final[Path] = (GET_NETWORK_ENGLAND_OSRM /
                                   "distances_per_site.parquet")

# Explicit per-mode paths, so a script can request walk or drive network
# distances directly (model_2's distance_method="network" takes a path,
# not just the MODE default above). Checked Sept 2026:
#   - walk: 20-min cap -> max ~2.16km. Under-covers LAMBDA_PANS's ~7,740m
#     decay length and the PaNS survey's own bins (up to 19,312m) - only
#     use for a deliberately local/walking-catchment analysis, not as the
#     general-purpose network distance.
#   - drive: 20-min cap -> max ~27.9km, full coverage of all 296 origins
#     and all 2,930 access points for the Oxford subset. Comfortably spans
#     LAMBDA_PANS's range - this is the sensible default for "network".
# Neither is strictly "correct" on its own: LAMBDA_PANS is fit across all
# four PaNS bins (0.5mi-12mi), which is itself a mixed-mode range, so the
# model is implicitly mode-agnostic. Drive covers the full range needed;
# walk is kept available for local-catchment work, not yet wired as the
# default anywhere. Don't trust the `site_id` column in either file - it's
# from a different vintage of the greenspace union (near-zero overlap with
# the current site_cat_access_union.csv site_id values); always rejoin via
# `access_pt_id`/`dest_id` instead.
DISTANCES_FINAL_WALK: Final[Path] = DATA / "get_network_england_osrm" / "walk" / "distances_final.parquet"
DISTANCES_FINAL_DRIVE: Final[Path] = DATA / "get_network_england_osrm" / "drive" / "distances_final.parquet"

# params_cfg.NETWORK_MODE -> OSRM file
DISTANCES_FINAL_BY_MODE: Final[dict] = {
    "drive": DISTANCES_FINAL_DRIVE,
    "walk": DISTANCES_FINAL_WALK,
}

# params_cfg.CLIP_AREA -> boundary file for optional study-area clipping
CLIP_BOUNDARIES: Final[dict] = {
    "oxford": DATA / "boundaries" / "oxford_lad_buffer_10mi.gpkg",  # already a 10-mile buffer
}

# =============================================================================
# MODEL OUTPUTS (written by examples/run_baseline.py)
# =============================================================================

OUTPUTS: Final[Path] = ROOT / "outputs"

# Canonical result: one row per site (site_id, visits + run metadata).
BASELINE_SITE_VISITS: Final[Path] = OUTPUTS / "baseline_site_visits.csv"

# Optional origin -> site visits (long-form, large: parquet only).
BASELINE_OD_VISITS: Final[Path] = OUTPUTS / "baseline_od_visits.parquet"

# =============================================================================
# ARCHIVED (superseded v1.1-format) INPUTS
# -----------------------------------------------------------------------------
# One row per site, includes QualityScore. Still needed for run_quality.py /
# run_oxford_north.py / run_quality_v12.py until quality scores + a clean
# one-row-per-site geometry exist in the new schema. Swap these out once
# that's ready.
# =============================================================================

ARCHIVED_SYNTHETIC_ORIGINS: Final[Path] = DATA_ARCHIVE / "synthetic_pop(in).csv"
ARCHIVED_SITE_CATALOGUE: Final[Path] = DATA_ARCHIVE / "site_catalogue(in).csv"
ARCHIVED_SITE_CATALOGUE_WITH_QUALITY: Final[Path] = DATA_ARCHIVE / "site_catalogue_with_quality.csv"
ARCHIVED_SITE_CATALOGUE_POLYGONS: Final[Path] = DATA_ARCHIVE / "site_catalogue_polygons.csv"

# =============================================================================
# EXTERNAL / REFERENCE DATA (not model inputs, used for validation/joins)
# =============================================================================

ORVAL_JOIN: Final[Path] = DATA_EXTERNAL / "join_orval.gpkg"
OVERTURE_JOIN: Final[Path] = DATA_EXTERNAL / "join_with_oxford.gpkg"
STRAVA_TIMESERIES: Final[Path] = (
        DATA_EXTERNAL /
        "agg_strava_oxford_greenspace_timeseries.parquet"
)
CBQ_TIMESERIES: Final[Path] = (
        DATA_EXTERNAL /
        "cbq_oxford_greenspace_q1_2025_dayonly_cleaned.gpkg"
)

# =============================================================================
# BOUNDARIES
# =============================================================================

OXFORD_LAD_BUFFER_10MI: Final[Path] = DATA_BOUNDARIES / "oxford_lad_buffer_10mi.gpkg"

# ONS English regions (Dec 2021, BUC), copied from the PAG repo
# (data/geographic_areas). Used as context outlines on England maps.
ENGLAND_REGIONS: Final[Path] = DATA_BOUNDARIES / "Regions_December_2021_EN_BUC.geojson"

# England-scale figures (src/visualisation/england_maps.py)
FIGURES_ENGLAND: Final[Path] = OUTPUTS / "figures_england"

# Full-resolution, coast-clipped LAD boundaries (Dec 2024, BFC), copied from the
# PAG repo. Used to measure site area on land only (params_cfg.SITE_AREA_LAND_ONLY).
LAND_BOUNDARY: Final[Path] = DATA_BOUNDARIES / "Local_Authority_Districts_December_2024_Boundaries_UK_BFC.gpkg"
# Cache of land-only site areas (derived data, not committed)
SITE_AREAS_LAND: Final[Path] = DATA / "site_area_ha_land.csv"
