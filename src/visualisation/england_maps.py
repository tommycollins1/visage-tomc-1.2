"""
England-scale maps of modelled visits per green space, comparing two
model_2 runs: distance-only (BETA_SIZE = 0) and distance + size (BETA_SIZE > 0).

About 80,000 sites can't be read as individual symbols at national scale, so
the figures are layered:
  1. national overview: visits summed into a 5 km hexagon grid, one panel per
     run on a shared log colour scale (where visits land);
  2. regional zooms: one symbol per site, area proportional to visits, shared
     scale across runs (which sites take them);
  3. what changes: share of visits by site-size class, rank-vs-rank density,
     and a national map of the median log2 ratio (size / distance-only).
Plus a CSV of the top sites under each run with their rank in the other.

Run from the repo root:  python -m src.visualisation.england_maps
Static PNGs (no basemap tiles, so no tile-server rate limits).
"""
from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, LogNorm, TwoSlopeNorm

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from paths_cfg import (  # noqa: E402
    BASELINE_SITE_VISITS, ENGLAND_REGIONS, FIGURES_ENGLAND, GREENSPACE_POLYGONS,
)

# Colour: sequential = one hue light->dark; diverging = blue/red, grey midpoint.
SEQ = LinearSegmentedColormap.from_list(
    "seq_blue", ["#cde2fb", "#86b6ef", "#3987e5", "#256abf", "#184f95", "#0d366b"])
DIV = LinearSegmentedColormap.from_list(
    "div_blue_red", ["#184f95", "#6da7ec", "#f0efec", "#ec8a89", "#b8302f"])
INK, MUTED, GRID = "#2b2b29", "#6b6b66", "#d9d8d4"

# Regional zooms: (label, centre E, centre N, half-width m)
ZOOMS = [
    ("London", 530000, 180000, 25000),
    ("Greater Manchester and Peak fringe", 385000, 400000, 25000),
    ("Bristol and Bath", 362000, 170000, 25000),
    ("Exeter and east Dartmoor", 285000, 90000, 25000),
]
SIZE_CLASSES = [0, 0.1, 1, 10, 100, 1000, np.inf]
SIZE_LABELS = ["<0.1", "0.1-1", "1-10", "10-100", "100-1,000", ">1,000"]


def _style(ax, title=None):
    ax.set_axis_off()
    ax.set_aspect("equal")
    if title:
        ax.set_title(title, loc="left", fontsize=11, color=INK)


def load_runs(dist_csv: Path, size_csv: Path) -> pd.DataFrame:
    # Area from the size run: that's the area the size term actually used
    # (land only when params_cfg.SITE_AREA_LAND_ONLY was on).
    d = pd.read_csv(dist_csv)[["site_id", "visits"]]
    s = pd.read_csv(size_csv)[["site_id", "visits", "beta_size", "area_ha"]]
    beta = float(s["beta_size"].iloc[0])
    df = d.merge(s.drop(columns="beta_size"), on="site_id", how="outer",
                 suffixes=("_dist", "_size"))
    if df.isna().any().any():
        raise ValueError("the two runs cover different sites")
    df["rank_dist"] = df["visits_dist"].rank(ascending=False, method="min").astype(int)
    df["rank_size"] = df["visits_size"].rank(ascending=False, method="min").astype(int)
    df["log2_ratio"] = np.log2(df["visits_size"] / df["visits_dist"])
    df.attrs["beta"] = beta
    return df


def site_points(df: pd.DataFrame) -> gpd.GeoDataFrame:
    """One point per site, inside its (largest) polygon part."""
    g = gpd.read_file(GREENSPACE_POLYGONS, columns=["polygon_id"])
    g = g[g["polygon_id"].isin(df["site_id"])]
    g["geometry"] = g.geometry.representative_point()
    g = g.rename(columns={"polygon_id": "site_id"})
    return g.merge(df, on="site_id")


def _hex_kw(regions):
    """Shared hexagon grid: hexagons with ~5 km sides (~8.7 km across)."""
    xmin, ymin, xmax, ymax = regions.total_bounds
    return dict(gridsize=(int((xmax - xmin) / 8660), int((ymax - ymin) / 10000)),
                extent=(xmin, xmax, ymin, ymax), mincnt=1, linewidths=0)


def fig_national(pts, regions, beta, out):
    fig, axes = plt.subplots(1, 2, figsize=(13, 7.6), facecolor="white")
    vmax = 0
    hb = []
    for ax, col in zip(axes, ["visits_dist", "visits_size"]):
        h = ax.hexbin(pts.geometry.x, pts.geometry.y, C=pts[col],
                      reduce_C_function=np.sum, **_hex_kw(regions))
        hb.append(h)
        vmax = max(vmax, h.get_array().max())
    norm = LogNorm(vmin=1e5, vmax=vmax)
    for ax, h, ttl in zip(axes, hb, ["Distance only", f"Distance + size (area^{beta:g})"]):
        h.set_cmap(SEQ)
        h.set_norm(norm)
        regions.boundary.plot(ax=ax, color=MUTED, linewidth=0.4)
        _style(ax, ttl)
    cb = fig.colorbar(hb[0], ax=axes, shrink=0.6, pad=0.02)
    cb.set_label("Modelled visits per year, summed per hexagon (5 km sides)", color=INK)
    fig.suptitle("Where green space visits land: England, ViSAGE 1.2 (network drive distances)",
                 x=0.02, y=0.95, ha="left", fontsize=13, color=INK)
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)


def fig_zooms(pts, polys, beta, out):
    # Scale is shared by the two runs within a region (so they compare directly)
    # but set per region, otherwise the largest national site flattens the rest.
    fig, axes = plt.subplots(len(ZOOMS), 2, figsize=(11.5, 5.4 * len(ZOOMS)), facecolor="white",
                             squeeze=False)
    for r, (label, cx, cy, hw) in enumerate(ZOOMS):
        box = (cx - hw, cy - hw, cx + hw, cy + hw)
        sub = pts.cx[box[0]:box[2], box[1]:box[3]]
        psub = polys.cx[box[0]:box[2], box[1]:box[3]]
        vmax = max(sub["visits_dist"].max(), sub["visits_size"].max())
        norm = LogNorm(vmin=vmax / 1e4, vmax=vmax)
        sm = plt.cm.ScalarMappable(norm=norm, cmap=SEQ)
        cb = fig.colorbar(sm, ax=axes[r, :].tolist(), shrink=0.8, pad=0.02)
        cb.set_label("Visits per site per year", color=INK)
        for c, col in enumerate(["visits_dist", "visits_size"]):
            ax = axes[r, c]
            psub.plot(ax=ax, color="#e4e3df", linewidth=0)
            s = sub.sort_values(col)
            ax.scatter(s.geometry.x, s.geometry.y, s=1 + 600 * s[col] / vmax,
                       c=s[col], cmap=SEQ, norm=norm, edgecolors="white", linewidths=0.4)
            ax.set_xlim(box[0], box[2]); ax.set_ylim(box[1], box[3])
            run = "distance only" if c == 0 else f"distance + size (area^{beta:g})"
            _style(ax, f"{label}: {run}")
    fig.text(0.02, 0.0, "One symbol per site; symbol area and colour both scale with visits. "
             "Scale is shared within each row, not between rows.", color=MUTED, fontsize=9)
    fig.savefig(out, dpi=170, bbox_inches="tight")
    plt.close(fig)


def fig_change(pts, regions, beta, out):
    df = pts
    fig = plt.figure(figsize=(16, 6), facecolor="white")
    gs = fig.add_gridspec(1, 3, width_ratios=[1.1, 1, 1.1], wspace=0.3)

    # (a) share of visits by size class
    ax = fig.add_subplot(gs[0])
    cls = pd.cut(df["area_ha"], SIZE_CLASSES, labels=SIZE_LABELS, right=False)
    share = df.groupby(cls, observed=False)[["visits_dist", "visits_size"]].sum()
    share = share / share.sum() * 100
    n_sites = cls.value_counts().reindex(SIZE_LABELS)
    y = np.arange(len(SIZE_LABELS))
    ax.barh(y + 0.2, share["visits_dist"], height=0.38, color="#86b6ef", label="Distance only")
    ax.barh(y - 0.2, share["visits_size"], height=0.38, color="#184f95",
            label=f"Distance + size (area^{beta:g})")
    for yi, (a, b) in enumerate(zip(share["visits_dist"], share["visits_size"])):
        ax.text(a + 0.5, yi + 0.2, f"{a:.0f}%", va="center", fontsize=8, color=MUTED)
        ax.text(b + 0.5, yi - 0.2, f"{b:.0f}%", va="center", fontsize=8, color=INK)
    ax.set_yticks(y, [f"{l} ha\n({n:,} sites)" for l, n in zip(SIZE_LABELS, n_sites)], fontsize=8)
    ax.set_xlabel("Share of all modelled visits (%)", color=INK)
    ax.set_title("Visits by site size", loc="left", color=INK)
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)
    ax.grid(axis="x", color=GRID, linewidth=0.5)

    # (b) rank vs rank (density, log ranks)
    ax = fig.add_subplot(gs[1])
    h = ax.hexbin(np.log10(df["rank_dist"]), np.log10(df["rank_size"]), gridsize=60,
                  bins="log", cmap=SEQ, mincnt=1, linewidths=0)
    lim = np.log10(len(df))
    ax.plot([0, lim], [0, lim], color=MUTED, linewidth=0.8, linestyle="--")
    ax.set_xlim(-0.1, lim + 0.1); ax.set_ylim(-0.1, lim + 0.1)
    ticks = [0, 1, 2, 3, 4, 5]
    tl = ["1", "10", "100", "1k", "10k", "100k"]
    ax.set_xticks(ticks, tl); ax.set_yticks(ticks, tl)
    ax.set_xlabel("Rank, distance only (1 = most visited)", color=INK)
    ax.set_ylabel("Rank, distance + size", color=INK)
    from scipy.stats import spearmanr
    rho = spearmanr(df["visits_dist"], df["visits_size"])[0]
    ax.set_title(f"Site rankings (Spearman rho = {rho:.2f})", loc="left", color=INK)
    fig.colorbar(h, ax=ax, shrink=0.8).set_label("Sites per cell", color=INK)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)

    # (c) where visits move: change in total visits per hexagon. (A per-site
    # median is uninformative here: most sites are small and lose everywhere.)
    ax = fig.add_subplot(gs[2])
    kw = _hex_kw(regions)
    hd = ax.hexbin(df.geometry.x, df.geometry.y, C=df["visits_dist"], reduce_C_function=np.sum, **kw)
    sum_d = hd.get_array().copy()
    hd.remove()
    hb = ax.hexbin(df.geometry.x, df.geometry.y, C=df["visits_size"], reduce_C_function=np.sum,
                   cmap=DIV, norm=TwoSlopeNorm(0, -3, 3), **kw)
    hb.set_array(np.clip(np.log2(np.maximum(hb.get_array(), 1) / np.maximum(sum_d, 1)), -3, 3))
    regions.boundary.plot(ax=ax, color=MUTED, linewidth=0.4)
    _style(ax, "Change in total visits per hexagon")
    cb = fig.colorbar(hb, ax=ax, shrink=0.8, pad=0.04, ticks=[-3, -2, -1, 0, 1, 2, 3])
    cb.ax.set_yticklabels(["1/8 or less", "1/4", "1/2", "no change", "x2", "x4", "x8 or more"])
    cb.set_label("Visits with size / distance only", color=INK)
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)


def top_sites_table(df: pd.DataFrame, out: Path, n: int = 25):
    cols = ["site_id", "area_ha", "visits_dist", "rank_dist", "visits_size", "rank_size"]
    top = pd.concat([df.nsmallest(n, "rank_dist").assign(top_in="distance only"),
                     df.nsmallest(n, "rank_size").assign(top_in="distance + size")])
    top[cols + ["top_in"]].round({"area_ha": 1, "visits_dist": 0, "visits_size": 0}).to_csv(out, index=False)


def main(dist_csv=BASELINE_SITE_VISITS, size_csv=None):
    size_csv = size_csv or BASELINE_SITE_VISITS.with_name("baseline_site_visits_size0p78.csv")
    FIGURES_ENGLAND.mkdir(parents=True, exist_ok=True)
    df = load_runs(Path(dist_csv), Path(size_csv))
    beta = df.attrs["beta"]
    regions = gpd.read_file(ENGLAND_REGIONS).to_crs(27700)
    pts = site_points(df)
    polys = gpd.read_file(GREENSPACE_POLYGONS, columns=["polygon_id"])
    print(f"{len(pts):,} sites mapped")
    fig_national(pts, regions, beta, FIGURES_ENGLAND / "01_national_overview.png")
    fig_zooms(pts, polys, beta, FIGURES_ENGLAND / "02_regional_zooms.png")
    fig_change(pts, regions, beta, FIGURES_ENGLAND / "03_what_changes.png")
    top_sites_table(df, FIGURES_ENGLAND / "top_sites_both_runs.csv")
    print(f"Wrote figures to {FIGURES_ENGLAND}")


if __name__ == "__main__":
    main()
