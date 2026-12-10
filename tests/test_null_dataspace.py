"""Tests for datasets with a NULL dataspace."""

import os
import subprocess
import sys

import numpy as np
import pytest

import pyfive

DIRNAME = os.path.dirname(__file__)
MAKE_NULL_DATASPACE_SCRIPT = os.path.join(DIRNAME, "make_null_dataspace_file.py")


@pytest.fixture(scope="module")
def null_dataspace_hdf5(tmp_path_factory):
    tmp_dir = tmp_path_factory.mktemp("null_dataspace")
    path = tmp_dir / "null_dataspace.hdf5"
    subprocess.run([sys.executable, MAKE_NULL_DATASPACE_SCRIPT, str(path)], check=True)
    return str(path)


def test_null_dataspace_dataset_metadata(null_dataspace_hdf5):
    with pyfive.File(null_dataspace_hdf5) as hfile:
        dset = hfile["null_ds"]
        assert dset.shape is None
        assert dset.ndim == 0
        assert dset.size is None
        assert dset.dtype == np.dtype("i4")


def test_null_dataspace_dataset_reads_as_empty(null_dataspace_hdf5):
    with pyfive.File(null_dataspace_hdf5) as hfile:
        dset = hfile["null_ds"]
        assert dset[()] == pyfive.Empty(dtype=np.dtype("i4"))
        assert dset[...] == pyfive.Empty(dtype=np.dtype("i4"))
        with pytest.raises(ValueError, match="Empty datasets cannot be sliced"):
            dset[:]


def test_null_dataspace_in_group(null_dataspace_hdf5):
    with pyfive.File(null_dataspace_hdf5) as hfile:
        assert list(hfile["grp"]) == ["null_inner"]
        dset = hfile["grp/null_inner"]
        assert dset.shape is None
        assert dset.dtype == np.dtype("f8")
        assert isinstance(dset[()], pyfive.Empty)


def test_datasets_beside_a_null_dataspace_still_read(null_dataspace_hdf5):
    with pyfive.File(null_dataspace_hdf5) as hfile:
        assert hfile["scalar_ds"][()] == np.float64(1.5)
        assert hfile["empty_ds"][()].shape == (0,)
        assert sorted(hfile.keys()) == ["empty_ds", "grp", "null_ds", "scalar_ds"]
