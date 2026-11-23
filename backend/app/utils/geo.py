"""Small geography helpers shared by the delivery and doctor modules.

Distances are straight-line great-circle values, not road routes. The doctor and
delivery estimates built on top of them are prototype approximations and are
labelled as such in API responses.
"""

from __future__ import annotations

from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_KM = 6371.0


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres (straight line, not a road route)."""
    delta_lat = radians(float(lat2) - float(lat1))
    delta_lon = radians(float(lon2) - float(lon1))
    a = (
        sin(delta_lat / 2) ** 2
        + cos(radians(float(lat1)))
        * cos(radians(float(lat2)))
        * sin(delta_lon / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * asin(sqrt(a))


def rounded_distance_km(
    from_lat: float,
    from_lon: float,
    to_lat: float | None,
    to_lon: float | None,
) -> float | None:
    """Return a rounded distance, or None when either endpoint is missing."""
    if to_lat is None or to_lon is None:
        return None
    return round(haversine_km(from_lat, from_lon, to_lat, to_lon), 2)
