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


def load_site_areas(polygons_path, id_col: str = "polygon_id") -> pd.Series:
    """
    Site area in hectares, indexed by site_id, from the union polygon layer
    (paths_cfg.GREENSPACE_POLYGONS, whose polygon_id is the destinations'
    site_id). Used for the model_2 size term (params_cfg.BETA_SIZE).

    Caveat: union polygon_ids can bundle disconnected parcels from the same
    tile (ISSUES.md #1), so some areas are the sum of several real sites.
    """
    g = gpd.read_file(polygons_path, columns=[id_col])
    if g.crs is None or g.crs.to_epsg() != 27700:
        g = g.to_crs(27700)
    area = pd.Series(g.geometry.area.to_numpy() / 1e4, index=g[id_col].to_numpy(),
                     name="area_ha")
    area.index.name = "site_id"
    # One row per polygon_id is expected; sum defensively if not.
    if area.index.duplicated().any():
        area = area.groupby(level=0).sum()
    return area
