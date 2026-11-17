# ViSAGE v1.2 — Known Data & Model Issues (found Sept 2026)

Consolidated from investigation work in September 2026, ahead of the PAG2
phase-2 kickoff. This file exists because the Cowork session task list is
session-local and doesn't carry over between chats — treat this as the
durable record. Update it as items get resolved.

---

## 1. Greenspace `site_id` / `polygon_id` is a processing artifact, not a real site

**Status: root cause found, fix designed, not yet applied.**

`greenspace_union.py`'s `overlay_by_dataset_tiled()` splits the study extent
into ~400 tiles for tractability. Within each tile, `dissolve_dataset()`
calls `unary_union()` on every polygon of one designation type (e.g. all
`agi` parcels) with no check for spatial connectivity - just that they
share a label and fall in the same tile. Net effect: a `polygon_id` can
bundle together many unrelated, disconnected real parcels (found: site 696,
46 disconnected fragments, an ordinary non-protected AGI site with no
legitimate reason to be multi-unit).

There's a second, related failure mode: a genuinely large single site that
spans multiple tiles gets torn into separate rows at the tile boundary,
with no re-stitching afterward - the opposite problem (splitting) rather
than merging.

**Fix (not yet applied)**, in `main()`, before `polygon_id` assignment:

```python
has_cols = [f"has_{d}" for d in datasets]

# STEP 1: re-dissolve across the WHOLE extent (not per-tile), grouped by
# designation-combination. Reunites tile-cut pieces of the same real site
# (they touch exactly at the tile seam) without re-merging genuinely
# different disconnected sites (they don't touch).
greenspace = greenspace.dissolve(by=has_cols, as_index=False)

# STEP 2: split by genuine connectivity - anything still disconnected
# after the full-extent re-dissolve is a real separate place (or a sliver
# artifact - see below), not a tile-cutting artifact.
greenspace = greenspace.explode(index_parts=False, ignore_index=True)

greenspace["polygon_id"] = range(len(greenspace))
```

Worth trying: removing tiling entirely for the OX (Oxford-only) scope,
since the polygon count there may be small enough to make one direct
`unary_union`/`overlay` pass tractable - would sidestep all tile-boundary
risk for that scope. Keep tiling + the two-step fix for the ALL/England
scope, where a full-extent union is likely still impractical.

**Separate, still-open concern (not addressed by the fix above):**
distinguishing genuine small/thin real AGI features (verges, paths - AGI
naturally includes many) from precision-loss sliver artifacts
(`set_precision`, `buffer(0)`, the 10m/100m overlay-retry fallback). A
small negative-buffer ("erosion") test - `geom.buffer(-0.5).is_empty` -
is the standard way to tell them apart; genuine real polygons keep some
interior after a small erosion, true numerical slivers vanish entirely.

**Also unresolved**: `dissolve_dataset` discards original per-polygon
identity - `dest_id_{i}` is set to the dataset name string, not the actual
contributing `dest_id` values. No way currently to trace a `polygon_id`
back to its original AGI/SSSI/SAC source record(s). Matters for
provenance if this dataset is going on Zenodo.

**Downstream chain once fixed:**
1. Re-run `greenspace_union.py` (OX scope first, faster to validate)
2. Check parts-count diagnostic: `geometry.apply(lambda g: len(g.geoms) if g.geom_type=='MultiPolygon' else 1)` should max out at 1
3. Re-run `greenspace_access_union.py` on the corrected union file - check the printed `n_dropped` count (access points >50m from any AGI polygon)
4. Regenerate `site_cat_access_union.csv`
5. Re-run the VISAGE baseline model, diff site-level visit totals against current results to quantify real impact
6. Replace the current Zenodo release once validated (not yet cited/finalised - clean swap, not an erratum)

---

## 2. Origins population inflated ~5x (year-summing bug)

**Status: confirmed present in the live file, fix identified, not yet applied.**

The underlying LSOA population source has one row per LSOA *per year*
(2020-2024, five years). An earlier read of it (both in exploratory
analysis and, confirmed by the user, in the actual generation of
`ox_synthetic_pop_origin.csv`) summed across all five years per LSOA
instead of averaging - inflating every origin's population, and the
total, by ~5x.

- Wrong (current live file): total population 2,556,187
- Correct (averaged across 2020-2024): total population 511,237
- 296 origins = 296 real LSOAs, one-to-one (origin_id is literally the LSOA code, e.g. `E01028649`) - **not** a spatial aggregation of multiple LSOAs, despite an earlier (wrong) hypothesis to that effect
- Corrected per-origin stats: mean ~1,727, min ~1,119, max ~9,750 (n=296) - matches real LSOA-scale population directly
- Uniformity confirmed: every origin has exactly 5 year-rows (`groupby('origin_id').size()` → `5: 296`, nothing else) - so the inflation is a clean, uniform 5x across every origin

**Why this likely doesn't affect rankings or % changes** (but does affect
absolute numbers): `model_2`'s visit allocation is `total_visits(i) ×
weight_share(i,j)`. A uniform population scaling cancels out of anything
comparative - rankings, Figure 5's rank changes, Figure 6's before/after %
deltas are all scale-invariant. It only distorts **absolute** visit-count
figures (e.g. "Site X receives ~360,000 visits/year"). Check whether either
near-complete project quotes any absolute visit numbers anywhere before
concluding this is fully inconsequential.

**Fix**: regenerate `ox_synthetic_pop_origin.csv` using `.mean()` per
LSOA-year-group rather than `.sum()` (prefer `.mean()` over `sum()/5` -
robust to any LSOA not having exactly 5 years present, though the `5:296`
check above confirms that's not currently an issue). Re-run baseline/
quality/scenario models afterward.

---

## 3. Baseline model uses an uncalibrated placeholder lambda

**Status: fix applied and visually validated (Sept 2026) - swapped to
LAMBDA_PANS in run_baseline.py. Before/after maps confirm the expected
effect: steep 1,500m decay was producing artificial "Extreme" hotspots
at small, isolated peripheral clusters (hyper-local monopoly - a site
with no nearby competitor absorbs ~100% of that cluster's demand
regardless of true scale). With LAMBDA_PANS's longer, survey-calibrated
range, sites compete over a wider catchment and extremes correctly
concentrate in central Oxford instead. Legend max dropped from >70k to
>44k, consistent with redistribution (same total demand, spread wider)
rather than a change in total demand. Still to do: confirm total visits
summed across all sites is unchanged between the two lambdas (sanity
check on normalization), then treat as done.**

`run_baseline.py` uses `BASELINE_LAMBDA_VALUE` (`params_cfg.py`, decay
length 1,500m) - the file's own comment calls this *"model_2's old
placeholder decay length-scale."* `run_quality.py` and `run_oxford_north.py`
both use `LAMBDA_PANS` (`distance_decay.py`) - genuinely fitted via
regression on the PaNS M2AQ6 survey distance-probability points. Computed
directly: `LAMBDA_PANS` ≈ 0.000129/m, decay length ≈ 7,740m - roughly
**5x longer range** than what `run_baseline.py` actually uses.

Related, smaller inconsistency: `VISITS_PER_PERSON = 50` (`params_cfg.py`,
labelled placeholder) vs. `VISITS_PER_PERSON_PER_YEAR = 100`
(`distance_decay.py`, used by the PaNS-calibrated path).

**Update**: confirmed there are no published figures - the NE deliverable
was a report, not something with figures already out in the world. So the
"would switching break reproducibility of a published result" concern
doesn't apply. This is a straightforward correctable bug: swap
`BASELINE_LAMBDA_VALUE` for `LAMBDA_PANS` (drop-in - both use the same
per-metre-rate convention, confirmed via `params_cfg.py`'s docstring), then
re-run and diff against current baseline outputs to see the scale of
change before treating it as done (see general note above: this shifts
every site-level number, not just a formality).

---

## 3b. Quality-sensitive gravity model omits the visits-per-person multiplier (~100x scale bug)

**Status: confirmed by reading the code directly, not yet fixed.**

`run_gravity_with_pans_lambda` and `run_gravity_with_lambda`
(`src/behaviour/distance_decay.py`) both scale origin demand as
`population × VISITS_PER_PERSON_PER_YEAR` (=100). `run_quality_sensitive_gravity`
(`src/model/quality_attractor.py`, line ~107) does not - it uses raw
`population` directly as `origin_visits`, no multiplier:

```python
origin_visits = (origins_df["population"].values.reshape(-1, 1))
```

Net effect in `run_quality.py`: `baseline_df` (built via
`run_gravity_with_pans_lambda`) and `quality_df` (built via
`run_quality_sensitive_gravity`) are on **different scales** - quality
visits are ~100x smaller than baseline visits, purely from the missing
multiplier, not because quality-sensitivity genuinely suppresses
visitation. The script's own printed table (`ranking[["site_id",
"visits_baseline", "visits_quality", ...]]`) shows them side by side as
if directly comparable - they are not. Same function is used in
`run_oxford_north.py`'s scenario path, so likely propagates there too.

**Not affected**: ranking *within* `quality_df` alone (uniform scale
factor doesn't change sort order), and `rank_change` (rank vs. rank).
**Affected**: any absolute `visits_quality` number, and any direct
comparison of `visits_quality` against `visits_baseline` or
`visits_scenario`.

**Fix**: add the same `VISITS_PER_PERSON_PER_YEAR` multiplier to
`run_quality_sensitive_gravity`'s `origin_visits` calculation, matching
the other two gravity functions.

---

## 3c. Network distance (OSRM) wired into model_2 as a switchable option

**Status: implemented and verified (Sept 2026).**

`model_2` now accepts `distance_method="euclidean"|"network"`, defaulting
to `"euclidean"` (no change to existing behaviour/callers). Network mode
loads pre-computed OSRM distances via `load_network_distances()`
(`src/model/distance.py`), which pushes the origin filter down at the
Parquet level (the drive file is 70M rows / ~900MB - a naive full read
gets OOM-killed) and always re-derives `site_id` by joining `dest_id`
against the current `site_cat_access_union.csv`'s `access_pt_id` - the
`site_id` column inside the OSRM files is from a different, stale vintage
of the greenspace union (0-54/939 overlap depending on mode) and must
never be used directly.

Checked both OSRM extracts (`data/get_network_england_osrm/{walk,drive}/`):
- **walk**: 20-min cap -> max ~2.16km. Only 292/296 origins and 2,544/2,930
  access points match. Badly under-covers `LAMBDA_PANS`'s ~7,740m decay
  length and the PaNS survey's own bins (up to 19,312m) - would silently
  truncate the model to local-walking-catchment-only if used as the
  general-purpose network distance. Path available
  (`paths_cfg.DISTANCES_FINAL_WALK`) but not wired as a default anywhere -
  deliberately deferred.
- **drive**: 20-min cap -> max ~27.9km. Full coverage: 296/296 origins,
  2,930/2,930 access points. Comfortably spans `LAMBDA_PANS`'s range -
  this is the sensible default when network mode is used
  (`paths_cfg.DISTANCES_FINAL_DRIVE`).

End-to-end test against real Oxford data: euclidean and network(drive)
give identical total visits (~51.12M, conserved by normalisation) with
full origin/site coverage in both.

**Open modelling question, not a code bug**: `LAMBDA_PANS` is fit across
all four PaNS bins (0.5mi-12mi), which is itself a mixed walk/drive range
- so neither pure-walk nor pure-drive network distance is strictly "the
correct one" for a model calibrated this way. Drive is the practical
default since it covers the full range without truncation, but this is
worth surfacing as a genuine open question ("is ViSAGE modelling
pedestrian or car catchments, or both?") rather than something resolved
by this fix. Good candidate for direct discussion rather than a silent
assumption in the code.

**Not yet done**: no example script (`run_baseline.py`,
`test_polygon_join.py`) has been switched to use `distance_method="network"`
by default - still euclidean everywhere until explicitly requested.

---

## 4. Quality score methodology is not implemented in this codebase

**Status: documentation gap, not a bug - just important to know.**

The NE report describes `QualityScore` as derived from OSM features
(naturalness, path quality, dog-friendliness, facilities, safety).
`quality_attractor.py`'s `extract_osm_features_stub()` is an explicit
placeholder - per its own docstring, "For ViSAGE 1.1, this function simply
returns the existing QualityScore column already present in the CSV." The
actual `A_j = QualityScore^β` transform is real and simple; how the
underlying `QualityScore` values in `site_catalogue_with_quality.csv` were
originally computed is not present anywhere in this codebase - must live
in a separate script, notebook, or external process. Worth tracking down
if anyone needs to explain or reproduce that methodology.

---

## 5. Marker placement in baseline_maps.py

**Status: minor, low priority.**

Current fix uses the centroid of a site's largest polygon sub-part for
marker placement. Better (more defensible, since it doesn't depend on the
still-imperfect union-polygon geometry) would be the centroid of the
site's own real access points instead. Small, independent change.

---

## 6. Deferred from the size-term work (logged 2026-11-16, not yet fixed)

**Status: known, deliberately left for later.** The baseline `model_2` path
now has a size term (`params_cfg.BETA_SIZE`); none of the items below were
touched.

- **Quality path uses Euclidean distances only.** `run_quality_sensitive_gravity`
  (`src/model/quality_attractor.py`, and `src/model_v12/`) never got the
  `distance_method` switch that `model_2` has, so quality runs aren't
  comparable with the network-distance baseline.
- **Placeholder QualityScores.** The quality path still reads uniform 0.3-0.9
  values, not the EO/PaNS score from the PAG `get_pans_site_quality` pipeline.
  That score is on the AGI layer (`OBJECTID`), not the union `site_id`; align them
  first (PAG decisions.md, Open questions).
- **`src/model_v12/quality_attractor.py` still omits visits per person** (#3b).
  The fix was applied in `src/model` but not mirrored in `model_v12`.
- **`LAMBDA_PANS` fit is weak.** It is fitted to four PaNS distance-band shares
  with no intercept, and ignores the unequal band widths (probability per band
  rather than per km). Refit as a density, or by maximum likelihood on the
  binned distances.
- **Size term and very large designated sites - partly fixed 2026-11-16.**
  The coastal buffer (protected sites clipped to UK + 1,000 m) inflated coastal
  SPA/SAC areas; site area is now measured on land only
  (`params_cfg.SITE_AREA_LAND_ONLY`). Still open: with `BETA_SIZE = 0.78`, sites
  over 1,000 ha take 7.7% of England's visits (Dark Peak alone 82.8m a year);
  tile-bundled polygons (#1) can still sum unrelated parcels; 0.78 was estimated
  on the AGI layer, not the union layer.

---

## Priority order (suggested)

1. Fix quality-model visits-per-person multiplier (#3b) - unambiguous bug, no judgment call needed, affects any figure built from `run_quality.py`/`run_oxford_north.py`'s absolute visit numbers
2. Confirm what lambda generated the published Figure 3 (#3) - determines whether that's a fix or a documentation task
3. Fix + regenerate origins population (#2) - contained, well-understood, high-confidence fix
4. Fix + regenerate greenspace site identity (#1) - larger, needs the two-step dissolve/explode approach, OX scope first
5. Re-run full model chain, diff results against current outputs, quantify real impact on both near-complete projects
6. Replace Zenodo dataset once everything above is validated
7. Track down quality-score provenance (#4) if needed for report defensibility
8. Marker placement (#5) - anytime, low stakes
