from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd


def load_destinations(path) -> gpd.GeoDataFrame:
    """
    Load and prepare destination data (greenspace catalogue).

    Returns
    -------
    gpd.GeoDataFrame
        GeoDataFrame with site_id and geometry in EPSG:27700.
    """
    destinations = pd.read_csv(path)

    destinations = destinations.rename(columns={"northing": "N", "easting": "E"})
    destinations["N"] = pd.to_numeric(destinations["N"])
    destinations["E"] = pd.to_numeric(destinations["E"])

    gdf = gpd.GeoDataFrame(
        destinations,
        geometry=gpd.points_from_xy(destinations["E"], destinations["N"]),
        crs="EPSG:27700",
    )

    return gdf


MIN_SITE_AREA_HA = 0.001  # floor for sites with no land area (smallest union polygon)


def load_site_areas(polygons_path, id_col: str = "polygon_id",
                    land_boundary_path=None, cache_path=None,
                    site_ids=None) -> pd.Series:
    """
    Site area in hectares, indexed by site_id, from the union polygon layer
    (paths_cfg.GREENSPACE_POLYGONS, whose polygon_id is the destinations'
    site_id). Used for the model_2 size term (params_cfg.BETA_SIZE).

    land_boundary_path : optional. If given (full-resolution, coast-clipped
        boundaries, e.g. LAD BFC), only the part of each site on land counts.
        Needed because protected sites (SPA/SAC/SSSI/Ramsar) were clipped to the
        UK boundary + 1,000 m buffer, so coastal sites keep sea and intertidal
        area (2026-11-16: sites over 1,000 ha were only 59% on land; Solent SPA
        0%). Sites wholly inside one district keep their full area; only the
        rest are intersected. Sites with no land at all get MIN_SITE_AREA_HA.
    site_ids : optional. Restrict to these sites (e.g. the destinations) - much
        faster for the land clip, since most union polygons aren't destinations.
    cache_path : optional. Land-only areas take a few minutes, so they are cached
        here and recomputed only if the polygons or boundaries are newer.

    Caveat: union polygon_ids can bundle disconnected parcels from the same
    tile (ISSUES.md #1), so some areas are the sum of several real sites.
    """
    if land_boundary_path is not None and cache_path is not None:
        cache_path = Path(cache_path)
        if cache_path.exists() and cache_path.stat().st_mtime > max(
                Path(polygons_path).stat().st_mtime,
                Path(land_boundary_path).stat().st_mtime):
            c = pd.read_csv(cache_path, index_col="site_id")["area_ha"]
            if site_ids is None or set(site_ids) <= set(c.index):
                print(f"load_site_areas: land-only areas from cache {cache_path.name}")
                return c

    g = gpd.read_file(polygons_path, columns=[id_col])
    if site_ids is not None:
        g = g[g[id_col].isin(set(site_ids))]
    if g.crs is None or g.crs.to_epsg() != 27700:
        g = g.to_crs(27700)
    area = pd.Series(g.geometry.area.to_numpy() / 1e4, index=g[id_col].to_numpy(),
                     name="area_ha")
    area.index.name = "site_id"
    # One row per polygon_id is expected; sum defensively if not.
    if area.index.duplicated().any():
        area = area.groupby(level=0).sum()

    if land_boundary_path is not None:
        # All UK districts, not England only: a few sites cross into Wales/Scotland.
        land = gpd.read_file(land_boundary_path).to_crs(27700)[["geometry"]]
        inside = gpd.sjoin(g, land, how="inner", predicate="within")[id_col].unique()
        rest = g[~g[id_col].isin(inside)]
        ov = gpd.overlay(rest, land, how="intersection", keep_geom_type=True)
        land_ha = (ov.geometry.area / 1e4).groupby(ov[id_col].to_numpy()).sum()
        full = area.copy()
        area.loc[rest[id_col].unique()] = 0.0
        area.loc[land_ha.index] = np.minimum(land_ha.to_numpy(), full.loc[land_ha.index].to_numpy())
        n_zero = int((area <= 0).sum())
        area = area.clip(lower=MIN_SITE_AREA_HA)
        print(f"load_site_areas: land only - {len(rest):,} sites clipped to the coastline, "
              f"{n_zero:,} with no land (set to {MIN_SITE_AREA_HA} ha); "
              f"total {full.sum():,.0f} -> {area.sum():,.0f} ha")
        if cache_path is not None:
            area.rename("area_ha").to_frame().to_csv(cache_path)
    return area
