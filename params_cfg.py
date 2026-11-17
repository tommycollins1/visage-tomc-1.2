"""
-------------------------------------------------------------------------------
Title: "params_cfg"
Description: "Single source of truth for model parameters used across
    ViSAGE 1.2 examples (visits per person, distance-decay lambda, quality
    sensitivity beta, Oxford North scenario definition). Paths live in
    paths_cfg.py - this file is model behaviour/tuning only.

    Distance-decay convention used throughout the codebase:
        weight = exp(-lambda_value * distance)
    lambda_value is a per-metre rate, NOT a metre length-scale. See
    CHANGELOG.md for the v1.1.1 fix that made this consistent across
    src/model/spatial_interaction.py, src/behaviour/distance_decay.py and
    src/model/quality_attractor.py.
"
Created: 12/08/2026
Author: tommycollins1 (trc207)
Notes:
    input:
    output:
-------------------------------------------------------------------------------
"""
from __future__ import annotations

from typing import Final

# =============================================================================
# BASELINE MODEL (model_2 / distance-only)
# =============================================================================
# Distance-decay lambda and visit frequency are calibrated from the PaNS
# survey (see src/behaviour/distance_decay.py for the regression fit) and
# re-exported here so every example script can pull all tuning parameters
# from this one file, per the module docstring above. Do not redefine a
# separate placeholder lambda/visits-per-person here - the Sept 2026 baseline
# lambda bug (1500m placeholder vs PaNS-calibrated ~7740m) came from exactly
# that: two names for the same concept living in two files.

from src.behaviour.distance_decay import (  # noqa: F401
    LAMBDA_PANS,
    VISITS_PER_PERSON_PER_YEAR,
)

# =============================================================================
# BASELINE RUN SETTINGS (read by examples/run_baseline.py)
# =============================================================================
# Edit these here - run_baseline.py takes no command-line arguments.

# Distance between origins and sites: "network" (OSRM road distance) or
# "euclidean" (straight line). NETWORK_MODE picks the OSRM extract
# ("drive" covers LAMBDA_PANS's range; "walk" caps at ~2.16km - see paths_cfg).
DISTANCE_METHOD: Final[str] = "network"
NETWORK_MODE: Final[str] = "drive"

# Keep origins whose id starts with this ("E" = England only; the origins file
# also holds Welsh "W01..." LSOAs that fall outside the England-only network).
# None keeps all origins.
COUNTRY_PREFIX: Final[str | None] = "E"

# Network only: drop origins OSRM had to snap further than this (metres) onto
# the road network. English origins are essentially all < 550m. None disables.
MAX_ORIGIN_SNAP_M: Final[float | None] = 1000

# Origins per model_2 call (exact - origins are normalised independently).
CHUNK_SIZE: Final[int] = 2000

# Outputs: the site table is always written; these are extras.
SAVE_OD: Final[bool] = False   # origin x site visits as parquet (large)
PLOT: Final[bool] = True      # map; needs polygons whose polygon_id matches site_id

# ---- Optional study-area clipping (None = full England run) -----------------
# Key into paths_cfg.CLIP_BOUNDARIES, e.g. "oxford". Origins AND destinations
# are both clipped to that boundary; results are within ~2% of the England-wide
# run for the core of the area (see src/data/clip_region.py).
CLIP_AREA: Final[str | None] = None

# ---- Site size term (attractiveness) -----------------------------------------
# Each site's distance-decay weight is multiplied by A_j = area_ha ** BETA_SIZE:
#     weight_ij = area_ha_j ** BETA_SIZE * exp(-LAMBDA_PANS * d_ij)
# 0 = off: every site is equally attractive (the distance-only baseline). With 0
# the size term is skipped entirely, so outputs are identical to the
# pre-2026-11-16 model. Quality is deliberately kept out of this term (see the
# quality-sensitive model below) so the two stay separable.
#
# Source of BETA_SIZE_PANS: PaNS destination-choice check, 2026-11-16 (PAG repo,
# src/data/get_pans_site_quality/choice.py, stage "choice"). Conditional logit on
# 17,994 PaNS visits across England, with latent homes inside the reported trip
# band: attractiveness ~ area^0.78 (SE 0.005) x exp(0.11 x standardised quality).
# Caveats when applying it here:
#   - it was estimated on the plain AGI layer (89,642 polygons, site_id =
#     OBJECTID), whereas ViSAGE sites come from the union layer
#     (paths_cfg.GREENSPACE_POLYGONS, polygon_id = site_id), whose area
#     distribution differs (smaller slivers; tile-bundled multi-part sites, see
#     ISSUES.md #1);
#   - the choice set and distances (straight line x 1.3, within trip band) differ
#     from ViSAGE's network distances and LAMBDA_PANS, so 0.78 is a transfer,
#     not a joint calibration.
# Recorded in PAG decisions.md ("ViSAGE" and "Site quality and attractiveness").
BETA_SIZE_PANS: Final[float] = 0.78

# The switch actually used by run_baseline.py: 0.0 = distance only,
# BETA_SIZE_PANS = distance + size (the 2026-11-16 England size run).
BETA_SIZE: Final[float] = BETA_SIZE_PANS

# Measure site area on land only (clip to the coast-following LAD boundaries,
# paths_cfg.LAND_BOUNDARY). Protected sites were clipped to the UK boundary +
# 1,000 m buffer, so without this coastal SPAs/SACs count sea and intertidal
# area (e.g. Solent SPA 32,950 ha raw, 7 ha on land). Only matters when
# BETA_SIZE != 0 (and for the area_ha column in the outputs).
SITE_AREA_LAND_ONLY: Final[bool] = True

# =============================================================================
# QUALITY-SENSITIVE MODEL
# =============================================================================

BETA_QUALITY: Final[float] = 1.0  # quality sensitivity exponent, A_j = QualityScore ** beta

# =============================================================================
# OXFORD NORTH SCENARIO
# =============================================================================

OXFORD_NORTH_ID: Final[str] = "OXFORD_NORTH"
OXFORD_NORTH_EASTING: Final[float] = 451900
OXFORD_NORTH_NORTHING: Final[float] = 208000
OXFORD_NORTH_POPULATION: Final[float] = 4000
