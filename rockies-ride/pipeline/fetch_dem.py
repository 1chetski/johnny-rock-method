"""Download Copernicus DEM GLO-30 (free, 30 m) for the Icefields Parkway and
re-project it to metres (UTM zone 11N) so Unreal gets true scale.

Source: the public Copernicus DEM bucket on AWS Open Data (no account needed).
© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under
COPERNICUS by the European Union and ESA; all rights reserved. (See CREDITS.md)
If a tile can't be downloaded, SRTM GL1 (NASA, public domain) is used instead.
"""
from __future__ import annotations

import math
import urllib.request
from pathlib import Path

import numpy as np

from pipeline.common import DATA, get_logger, load_config, write_json

log = get_logger("dem")
UTM_EPSG = 32611    # WGS 84 / UTM zone 11N - covers Banff & Jasper
COP_URL = ("https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM/"
           "Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM.tif")
SRTM_URL = "https://s3.amazonaws.com/elevation-tiles-prod/skadi/{ns}{lat:02d}/{ns}{lat:02d}{ew}{lon:03d}.hgt.gz"


def bounds(cfg) -> tuple[float, float, float, float]:
    r = cfg["route"]
    m = r["margin_km"]
    dlat = m / 111.0
    dlon = m / (111.0 * math.cos(math.radians((r["south_lat"] + r["north_lat"]) / 2)))
    return r["west_lon"] - dlon, r["south_lat"] - dlat, r["east_lon"] + dlon, r["north_lat"] + dlat


def _download(url: str, dest: Path) -> bool:
    if dest.exists() and dest.stat().st_size > 1000:
        return True
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        log.info("downloading %s", url)
        req = urllib.request.Request(url, headers={"User-Agent": "rockies-ride/1.0"})
        with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        tmp.replace(dest)
        return True
    except Exception as e:  # noqa: BLE001
        log.info("  not available (%s)", e)
        tmp.unlink(missing_ok=True)
        return False


def fetch_tiles(cfg) -> list[Path]:
    w, s, e, n = bounds(cfg)
    tiles = []
    # a little extra so the re-projected (rotated) rectangle is fully covered
    for lat in range(math.floor(s - 0.15), math.floor(n + 0.15) + 1):
        for lon in range(math.floor(w - 0.25), math.floor(e + 0.25) + 1):
            ns, ew = ("N" if lat >= 0 else "S"), ("E" if lon >= 0 else "W")
            alat, alon = abs(lat), abs(lon)
            cop = DATA / f"cop30_{ns}{alat:02d}_{ew}{alon:03d}.tif"
            if _download(COP_URL.format(ns=ns, lat=alat, ew=ew, lon=alon), cop):
                tiles.append(cop)
                continue
            import gzip
            gz = DATA / f"srtm_{ns}{alat:02d}{ew}{alon:03d}.hgt.gz"
            if _download(SRTM_URL.format(ns=ns, lat=alat, ew=ew, lon=alon), gz):
                hgt = gz.with_suffix("")
                hgt.write_bytes(gzip.decompress(gz.read_bytes()))
                tiles.append(hgt)
            else:
                raise RuntimeError(f"No elevation data could be downloaded for {lat},{lon}. Check the internet connection.")
    return tiles


def build_utm_dem(cfg, res_m: float = 30.0) -> Path:
    """Mosaic + reproject to UTM 11N at res_m. Writes build/data/dem_utm.tif."""
    import rasterio
    from rasterio.merge import merge
    from rasterio.warp import calculate_default_transform, reproject, Resampling, transform_bounds

    out = DATA / "dem_utm.tif"
    if out.exists():
        return out
    tiles = fetch_tiles(cfg)
    srcs = [rasterio.open(t) for t in tiles]
    w, s, e, n = bounds(cfg)
    mosaic, mtrans = merge(srcs, bounds=(w - 0.25, s - 0.15, e + 0.25, n + 0.15), nodata=-32767)
    crs = srcs[0].crs or "EPSG:4326"
    for src in srcs:
        src.close()
    dst_crs = f"EPSG:{UTM_EPSG}"
    l, b, r, t = transform_bounds(crs, dst_crs, w, s, e, n)
    width = int((r - l) / res_m)
    height = int((t - b) / res_m)
    from rasterio.transform import from_origin
    dtrans = from_origin(l, t, res_m, res_m)
    dst = np.full((height, width), np.nan, np.float32)
    reproject(mosaic[0].astype(np.float32), dst, src_transform=mtrans, src_crs=crs,
              dst_transform=dtrans, dst_crs=dst_crs, resampling=Resampling.cubic, src_nodata=-32767, dst_nodata=np.nan)
    # fill tiny holes (voids) from neighbours
    if np.isnan(dst).any():
        from scipy import ndimage
        idx = ndimage.distance_transform_edt(np.isnan(dst), return_distances=False, return_indices=True)
        dst = dst[tuple(idx)]
    with rasterio.open(out, "w", driver="GTiff", height=height, width=width, count=1, dtype="float32",
                       crs=dst_crs, transform=dtrans, compress="deflate") as f:
        f.write(dst, 1)
    write_json(DATA / "dem_info.json", {"epsg": UTM_EPSG, "res_m": res_m, "left": l, "top": t,
                                        "width": width, "height": height,
                                        "min_m": float(dst.min()), "max_m": float(dst.max()),
                                        "tiles": [p.name for p in tiles]})
    log.info("DEM ready: %dx%d px at %.0f m, %.0f-%.0f m altitude", width, height, res_m, dst.min(), dst.max())
    return out


class Dem:
    """Elevation lookup in UTM metres (bilinear)."""

    def __init__(self, path: Path | None = None):
        import rasterio
        path = path or DATA / "dem_utm.tif"
        with rasterio.open(path) as f:
            self.z = f.read(1).astype(np.float32)
            self.t = f.transform
        self.res = self.t.a
        self.left, self.top = self.t.c, self.t.f
        self.h, self.w = self.z.shape

    def sample(self, x, y):
        from scipy import ndimage
        col = (np.asarray(x) - self.left) / self.res - 0.5
        row = (self.top - np.asarray(y)) / self.res - 0.5
        return ndimage.map_coordinates(self.z, [np.atleast_1d(row), np.atleast_1d(col)], order=1, mode="nearest")

    def window(self, left, top, size_px, spacing):
        """Resample a square area (top-left corner, metres) to size_px x size_px at spacing (bicubic)."""
        from scipy import ndimage
        xs = left + np.arange(size_px) * spacing
        ys = top - np.arange(size_px) * spacing
        cols = (xs - self.left) / self.res - 0.5
        rows = (self.top - ys) / self.res - 0.5
        rr, cc = np.meshgrid(rows, cols, indexing="ij")
        return ndimage.map_coordinates(self.z, [rr, cc], order=3, mode="nearest").astype(np.float32)


if __name__ == "__main__":
    build_utm_dem(load_config())
