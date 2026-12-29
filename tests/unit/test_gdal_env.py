"""GDAL environment configuration tests: main defaults vs tiling-worker scaling."""

import pytest

from heightpipe.geo import gdal_env

pytest.importorskip("osgeo.gdal")


def test_worker_gdal_config_scales_threads_and_cache_and_restores_defaults():
    from osgeo import gdal

    gdal_env.reset_gdal_config()
    gdal_env.configure_gdal()
    assert gdal.GetConfigOption("GDAL_NUM_THREADS") == "ALL_CPUS"
    assert gdal.GetConfigOption("GDAL_CACHEMAX") == str(gdal_env.DEFAULT_CACHE_MB)
    try:
        gdal_env.configure_worker_gdal()
        assert gdal.GetConfigOption("GDAL_NUM_THREADS") == str(gdal_env.TILING_WORKER_NUM_THREADS)
        assert gdal.GetConfigOption("GDAL_CACHEMAX") == str(gdal_env.TILING_WORKER_CACHE_MB)
        assert int(gdal_env.TILING_WORKER_CACHE_MB) < gdal_env.DEFAULT_CACHE_MB
        assert 1 <= gdal_env.TILING_WORKER_NUM_THREADS <= 2
    finally:
        gdal_env.reset_gdal_config()
        gdal_env.configure_gdal()
    assert gdal.GetConfigOption("GDAL_NUM_THREADS") == "ALL_CPUS"
    assert gdal.GetConfigOption("GDAL_CACHEMAX") == str(gdal_env.DEFAULT_CACHE_MB)
