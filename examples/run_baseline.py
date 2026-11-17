"""
Baseline (distance-only) ViSAGE run, England scale.

All settings live in params_cfg.py (section "BASELINE RUN SETTINGS"); paths in
paths_cfg.py. Nothing is passed on the command line.

Writes the site-level result table (the canonical output):
    outputs/baseline_site_visits.csv   -> site_id, visits + run metadata
Optionally (params_cfg.SAVE_OD / PLOT):
    outputs/baseline_od_visits.parquet (origin x site visits)
    a map of the result (needs polygons whose polygon_id matches site_id)

Origins are processed in chunks: model_2 normalises per origin, so chunking
is exact, and it keeps memory bounded (the drive OSRM file is ~70M rows).

Optional sub-region runs: set params_cfg.CLIP_AREA (default None = full
England run). Origins and destinations are both clipped to the area. Clipped
runs write suffixed files (e.g. baseline_site_visits_oxford.csv) so they never
overwrite the national result.

Optional site size term: set params_cfg.BETA_SIZE (0 = off, distance-only).
Runs with a size term write files suffixed with the exponent (e.g.
baseline_site_visits_size0p78.csv), so both runs can sit side by side.
"""
from __future__ import annotations

import pandas as pd

import params_cfg as P
from paths_cfg import (
    SYNTHETIC_ORIGINS,
    GREENSPACE_DESTINATIONS,
    GREENSPACE_POLYGONS,
    DISTANCES_FINAL_BY_MODE,
    CLIP_BOUNDARIES,
    OUTPUTS,
    BASELINE_SITE_VISITS,
    BASELINE_OD_VISITS,
    LAND_BOUNDARY,
    SITE_AREAS_LAND,
)
from src.data.load_origins import load_origins
from src.data.load_destinations import load_destinations, load_site_areas
from src.model.spatial_interaction import model_2


def main():
    OUTPUTS.mkdir(parents=True, exist_ok=True)

    method = P.DISTANCE_METHOD
    net_path = DISTANCES_FINAL_BY_MODE[P.NETWORK_MODE] if method == "network" else None
    max_snap = P.MAX_ORIGIN_SNAP_M if method == "network" else None

    origins_gdf = load_origins(path=SYNTHETIC_ORIGINS,
                               country_prefix=P.COUNTRY_PREFIX)
    dest_gdf = load_destinations(path=GREENSPACE_DESTINATIONS)

    # ---- site areas (size term; area also saved for mapping) ---------------
    beta_size = float(P.BETA_SIZE)
    site_area_ha = load_site_areas(
        GREENSPACE_POLYGONS,
        land_boundary_path=LAND_BOUNDARY if P.SITE_AREA_LAND_ONLY else None,
        cache_path=SITE_AREAS_LAND if P.SITE_AREA_LAND_ONLY else None,
        site_ids=dest_gdf["site_id"].unique(),
    )

    # ---- optional clipping -------------------------------------------------
    clip_name = None
    site_out, od_out = BASELINE_SITE_VISITS, BASELINE_OD_VISITS
    if P.CLIP_AREA:
        from src.data.clip_region import load_region, clip_points
        if P.CLIP_AREA not in CLIP_BOUNDARIES:
            raise KeyError(f"CLIP_AREA {P.CLIP_AREA!r} not in "
                           f"paths_cfg.CLIP_BOUNDARIES {list(CLIP_BOUNDARIES)}")
        clip_name, geom = load_region(CLIP_BOUNDARIES[P.CLIP_AREA])
        origins_gdf = clip_points(origins_gdf, geom, "origins")
        dest_gdf = clip_points(dest_gdf, geom, "destination access points")
        suffix = f"_{P.CLIP_AREA}"
        site_out = BASELINE_SITE_VISITS.with_name(
            f"{BASELINE_SITE_VISITS.stem}{suffix}{BASELINE_SITE_VISITS.suffix}")
        od_out = BASELINE_OD_VISITS.with_name(
            f"{BASELINE_OD_VISITS.stem}{suffix}{BASELINE_OD_VISITS.suffix}")
    if beta_size != 0.0:
        tag = "_size" + f"{beta_size:g}".replace(".", "p").replace("-", "m")
        site_out = site_out.with_name(f"{site_out.stem}{tag}{site_out.suffix}")
        od_out = od_out.with_name(f"{od_out.stem}{tag}{od_out.suffix}")

    origins = origins_gdf.drop(columns="geometry")
    destinations = dest_gdf.drop(columns="geometry")

    expected_total = float(origins["population"].sum() * P.VISITS_PER_PERSON_PER_YEAR)

    site_totals = pd.Series(dtype="float64")
    allocated_origins: set = set()
    od_writer = None

    for start in range(0, len(origins), P.CHUNK_SIZE):
        chunk = origins.iloc[start:start + P.CHUNK_SIZE]
        m2 = model_2(
            origins_df=chunk,
            destinations_df=destinations,
            visits_per_person=P.VISITS_PER_PERSON_PER_YEAR,
            lambda_value=P.LAMBDA_PANS,
            distance_method=method,
            network_distances_path=net_path,
            max_origin_snap_m=max_snap,
            site_area_ha=site_area_ha,
            beta_size=beta_size,
        )

        site_totals = site_totals.add(m2.groupby("site_id")["visits"].sum(),
                                      fill_value=0.0)
        allocated_origins.update(m2["origin_id"].unique())

        if P.SAVE_OD:
            import pyarrow as pa
            import pyarrow.parquet as pq
            tbl = pa.Table.from_pandas(m2, preserve_index=False)
            if od_writer is None:
                od_writer = pq.ParquetWriter(od_out, tbl.schema)
            od_writer.write_table(tbl)

        print(f"  origins {start:,}-{start + len(chunk):,} / {len(origins):,}",
              flush=True)

    if od_writer is not None:
        od_writer.close()

    # ---- site-level table (canonical output) ------------------------------
    site_visits = site_totals.rename("visits").rename_axis("site_id").reset_index()
    allocated = float(site_visits["visits"].sum())

    site_visits["distance_method"] = method
    site_visits["network_mode"] = P.NETWORK_MODE if method == "network" else ""
    site_visits["lambda_value"] = P.LAMBDA_PANS
    site_visits["visits_per_person"] = P.VISITS_PER_PERSON_PER_YEAR
    site_visits["beta_size"] = beta_size
    site_visits["area_ha"] = site_visits["site_id"].map(site_area_ha)
    site_visits["area_land_only"] = bool(P.SITE_AREA_LAND_ONLY)
    if clip_name is not None:
        site_visits["clip_area"] = clip_name
    site_visits.to_csv(site_out, index=False)

    # ---- sanity checks -----------------------------------------------------
    n_missing = len(set(origins["origin_id"]) - allocated_origins)
    print(f"\nWrote {site_out} ({len(site_visits):,} sites)")
    if P.SAVE_OD:
        print(f"Wrote {od_out}")
    print(f"Visits allocated: {allocated:,.0f} of {expected_total:,.0f} "
          f"({allocated / expected_total:.2%}); "
          f"{n_missing:,} origins received no allocation "
          f"(no sites within threshold, or dropped by snap filter)")
    print(site_visits["visits"].describe().round(0).to_string())

    if P.PLOT:
        import geopandas as gpd
        from src.visualisation.baseline_maps import plot_greenspace_visits_osm

        polygons = (gpd.read_file(GREENSPACE_POLYGONS)
                    .rename(columns={"polygon_id": "site_id"}))
        plot_greenspace_visits_osm(
            model_df=site_visits[["site_id", "visits"]],
            polygons_gdf=polygons,
            title=("England Greenspace Visit Volume (Baseline, distance-only)"
                   if beta_size == 0.0 else
                   f"England Greenspace Visit Volume (distance + size, beta={beta_size:g})"),
            id_col="site_id",
        )


if __name__ == "__main__":
    main()
