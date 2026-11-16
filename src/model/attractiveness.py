"""
Attractiveness functions for ViSAGE 1.1.

Combines:
- size (optional)
- quality (from QualityScore)
- other amenity weights (future extension)
into a single A_j term for spatial interaction.
"""

import numpy as np
import pandas as pd


def size_attractiveness(site_area_ha: pd.Series, beta_size: float) -> pd.Series:
    """
    Size-only attractiveness, A_j = area_ha ** beta_size, indexed by site_id.

    Used by model_2 (src/model/spatial_interaction.py) for the size term set by
    params_cfg.BETA_SIZE. Kept separate from quality on purpose: the quality
    score is size-free, and the two terms are combined only multiplicatively.
    The area unit does not matter for the allocation (a change of unit scales
    every A_j by the same factor, which cancels in each origin's normalisation).
    """
    area = pd.to_numeric(site_area_ha, errors="raise")
    if (area <= 0).any() or area.isna().any():
        bad = area[(area <= 0) | area.isna()]
        raise ValueError(f"{len(bad)} sites have a missing or non-positive area, "
                         f"e.g. {bad.index[:5].tolist()}")
    return np.power(area, beta_size)


def combine_attractiveness(quality_scores,
                           size_ha=None,
                           beta_quality=1.0,
                           beta_size=0.0):
    """
    Combine multiple components into a single attractiveness A_j.

    Parameters
    ----------
    quality_scores : array-like
        Normalised quality scores in [0, 1].
    size_ha : array-like or None
        Site size in hectares (optional). If None, ignored.
    beta_quality : float
        Exponent for quality sensitivity.
    beta_size : float
        Exponent for size sensitivity.

    Returns
    -------
    ndarray
        Attractiveness values A_j (length = n_sites).
    """
    quality_scores = np.asarray(quality_scores)

    # Base: quality component
    A = np.power(quality_scores, beta_quality)

    # Optional: size component
    if size_ha is not None and beta_size != 0.0:
        size_ha = np.asarray(size_ha)
        # Avoid zeros / negatives
        size_ha = np.maximum(size_ha, 1e-6)
        A *= np.power(size_ha, beta_size)

    return A
