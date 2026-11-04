"""
Optional study-area clipping for ViSAGE runs.

Clips BOTH origins and destinations to the same boundary (e.g. the Oxford
10-mile LAD buffer), so a sub-area can be run on its own. Off unless
params_cfg.CLIP_AREA is set.

Accuracy note (Oxford test, Oct 2026, vs the England-wide run, sites within
4.5km of the centre): visits are ~1.6% too high on average (worst site 5%).
Sites near the rim of the clipped area are inflated more (up to ~20%), because
origins there lose the sites beyond the rim - so report on the core and treat
the outer ring as scaffolding. The clipped run is therefore NOT an exact slice
of the national run.

A more exact variant (origins clipped, all destinations kept; "demand" and
"supply" views) was built and tested - see docs/paper2_subarea_views.md.
"""
from __future__ import annotations

import geopandas as gpd


def load_region(boundary_path):
    """Return (name, geometry) for the boundary, in EPSG:27700."""
    gdf = gpd.read_file(boundary_path)
    if gdf.crs is None or gdf.crs.to_epsg() != 27700:
        gdf = gdf.to_crs(27700)
    geom = (gdf.geometry.union_all() if hasattr(gdf.geometry, "union_all")
            else gdf.geometry.unary_union)
    name = str(gdf["LAD24NM"].iloc[0]) if "LAD24NM" in gdf.columns else "area"
    return name, geom


def clip_points(gdf: gpd.GeoDataFrame, geom, label: str) -> gpd.GeoDataFrame:
    """Keep the point rows of gdf that fall inside geom."""
    out = gdf[gdf.within(geom)]
    print(f"clip: kept {len(out):,}/{len(gdf):,} {label}")
    return out
