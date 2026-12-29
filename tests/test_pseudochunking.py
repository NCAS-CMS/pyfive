import pytest
import numpy as np
import pyfive
import h5py
import io
from pathlib import Path

DIRNAME = Path(__file__).parent
DATASET_MULTIDIM_HDF5_FILE = DIRNAME / "data/dataset_multidim.hdf5"


@pytest.fixture
def setup_data():
    file_like = io.BytesIO()
    f = h5py.File(file_like, "w", libver="earliest")
    nx, ny = 600, 400
    data = np.arange(nx * ny).reshape(nx, ny)
    f.create_dataset("var1", shape=(nx, ny), dtype="<i4", data=data, track_times=False)
    f.close()

    with pyfive.File(file_like, "r") as f:
        var1 = f["var1"]
        # use 100 KB as the chunk size
        var1.id.set_pseudo_chunk_size(0.1)

    return var1, data


def test_get_direct_from_contiguous(setup_data):
    var1, data = setup_data
    result = var1[...]
    np.testing.assert_array_equal(result, data)


def test_get_direct_from_contiguous_with_slice(setup_data):
    var1, data = setup_data

    via_file = var1[10:50, 2:5]
    via_data = data[10:50, 2:5]

    np.testing.assert_array_equal(via_file, via_data)


@pytest.fixture
def setup_multidim_data():
    # The pseudo-chunk shape derived from this size does not span the
    # last dimension of the (2, 3, 4, 5) contiguous dataset.
    file_like = io.BytesIO(DATASET_MULTIDIM_HDF5_FILE.read_bytes())
    data = np.arange(120).reshape(2, 3, 4, 5)
    with pyfive.File(file_like, "r") as f:
        var = f["d"]
        var.id.set_pseudo_chunk_size(0.00001)
        yield var, data


def test_pseudo_chunk_not_spanning_last_dimension(setup_multidim_data):
    var, data = setup_multidim_data
    np.testing.assert_array_equal(var[:], data)


def test_pseudo_chunk_not_spanning_last_dimension_slice(setup_multidim_data):
    var, data = setup_multidim_data
    np.testing.assert_array_equal(var[1, 1:3, :, 1:4], data[1, 1:3, :, 1:4])
    np.testing.assert_array_equal(var[:, :, -1, -2:], data[:, :, -1, -2:])


def test_pseudo_chunk_smaller_than_element(setup_multidim_data):
    var, data = setup_multidim_data
    # Smaller than a single (4-byte) element; this used to loop forever
    # while deriving the pseudo-chunk shape.
    var.id.set_pseudo_chunk_size(0.000001)
    np.testing.assert_array_equal(var[:], data)
    np.testing.assert_array_equal(var[0, :, 2, 1:4], data[0, :, 2, 1:4])

