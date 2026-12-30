"""Unit tests for reading HDF5 boolean datasets, attributes, and types."""

import io

import h5py
import numpy as np
import pytest
from numpy.testing import assert_array_equal

import pyfive


@pytest.mark.parametrize("libver", ["earliest", "v108", "latest"])
def test_bool_datasets_contiguous_and_scalar(tmp_path, libver):
    path = tmp_path / f"bool_{libver}.h5"
    arr_1d = np.array([True, False, True, False, True], dtype=bool)
    arr_2d = np.array([[True, False, True], [False, True, False]], dtype=bool)

    with h5py.File(path, "w", libver=libver) as hfile:
        hfile.create_dataset("contiguous_1d", data=arr_1d)
        hfile.create_dataset("contiguous_2d", data=arr_2d)
        hfile.create_dataset("scalar_true", data=np.bool_(True))
        hfile.create_dataset("scalar_false", data=np.bool_(False))
        hfile.create_dataset("empty", shape=(0,), dtype=bool)
        hfile.create_dataset("unallocated_default", shape=(4,), dtype=bool)
        hfile.create_dataset(
            "unallocated_true",
            shape=(4,),
            dtype=bool,
            fillvalue=True,
        )

    with h5py.File(path, "r") as hfile, pyfive.File(path) as pfile:
        for name in hfile:
            hd = hfile[name]
            pd = pfile[name]
            assert pd.dtype == np.dtype("bool")
            assert pd.dtype == hd.dtype
            assert pyfive.check_enum_dtype(pd.dtype) is None
            assert pyfive.check_dtype(enum=pd.dtype) is None
            assert pd.fillvalue == hd.fillvalue
            assert isinstance(pd.fillvalue, np.bool_)
            assert_array_equal(pd[...], hd[...])
            assert pd[...].dtype == np.dtype("bool")


@pytest.mark.parametrize("libver", ["earliest", "v108"])
def test_bool_datasets_chunked_and_compressed(tmp_path, libver):
    path = tmp_path / f"bool_chunked_{libver}.h5"
    arr_2d = np.array([[True, False, True], [False, True, False]], dtype=bool)

    with h5py.File(path, "w", libver=libver) as hfile:
        hfile.create_dataset(
            "chunked_gzip",
            data=arr_2d,
            chunks=(1, 3),
            compression="gzip",
            shuffle=True,
        )
        hfile.create_dataset("unallocated_default", shape=(4,), chunks=(2,), dtype=bool)
        hfile.create_dataset(
            "unallocated_true",
            shape=(4,),
            chunks=(2,),
            dtype=bool,
            fillvalue=True,
        )

    with h5py.File(path, "r") as hfile, pyfive.File(path) as pfile:
        for name in hfile:
            hd = hfile[name]
            pd = pfile[name]
            assert pd.dtype == np.dtype("bool")
            assert pd.dtype == hd.dtype
            assert pyfive.check_enum_dtype(pd.dtype) is None
            assert pd.fillvalue == hd.fillvalue
            assert isinstance(pd.fillvalue, np.bool_)
            assert_array_equal(pd[...], hd[...])
            assert pd[...].dtype == np.dtype("bool")


def test_bool_non_posix_buffer():
    arr = np.array([[True, False], [False, True]], dtype=bool)
    buf = io.BytesIO()
    with h5py.File(buf, "w") as hfile:
        hfile.create_dataset("contiguous", data=arr)
        hfile.create_dataset("chunked", data=arr, chunks=(1, 2))
    buf.seek(0)

    with pyfive.File(buf) as pfile:
        for name in ("contiguous", "chunked"):
            dset = pfile[name]
            assert dset.dtype == np.dtype("bool")
            assert pyfive.check_enum_dtype(dset.dtype) is None
            assert_array_equal(dset[...], arr)


@pytest.mark.parametrize("libver", ["earliest", "latest"])
def test_bool_attributes(tmp_path, libver):
    path = tmp_path / f"bool_attrs_{libver}.h5"
    with h5py.File(path, "w", libver=libver) as hfile:
        hfile.attrs["scalar_true"] = np.bool_(True)
        hfile.attrs["scalar_false"] = np.bool_(False)
        hfile.attrs["arr"] = np.array([True, False, True], dtype=bool)
        hfile.attrs["empty"] = h5py.Empty(dtype=np.dtype("bool"))

    with h5py.File(path, "r") as hfile, pyfive.File(path) as pfile:
        for name in ("scalar_true", "scalar_false"):
            assert pfile.attrs[name] == hfile.attrs[name]
            assert isinstance(pfile.attrs[name], np.bool_)
        assert_array_equal(pfile.attrs["arr"], hfile.attrs["arr"])
        assert pfile.attrs["arr"].dtype == np.dtype("bool")
        assert isinstance(pfile.attrs["empty"], pyfive.Empty)
        assert pfile.attrs["empty"].dtype == np.dtype("bool")


@pytest.mark.parametrize("libver", ["earliest", "latest"])
def test_bool_in_compound_dataset_and_attr(tmp_path, libver):
    path = tmp_path / f"bool_compound_{libver}.h5"
    dt_first = np.dtype([("flag", bool), ("value", "<i4")])
    dt_multi = np.dtype([("a", bool), ("b", bool), ("x", "<f8")])
    data_first = np.array([(True, 7), (False, -3)], dtype=dt_first)
    data_multi = np.array([(True, False, 1.5), (False, True, 2.5)], dtype=dt_multi)

    with h5py.File(path, "w", libver=libver) as hfile:
        hfile.create_dataset("first", data=data_first)
        hfile.create_dataset("multi", data=data_multi)
        hfile.attrs["comp_attr"] = data_first

    with h5py.File(path, "r") as hfile, pyfive.File(path) as pfile:
        for name in ("first", "multi"):
            assert pfile[name].dtype == hfile[name].dtype
            assert_array_equal(pfile[name][...], hfile[name][...])
        assert pfile.attrs["comp_attr"].dtype == hfile.attrs["comp_attr"].dtype
        assert_array_equal(pfile.attrs["comp_attr"], hfile.attrs["comp_attr"])


def test_bool_named_datatype(tmp_path):
    path = tmp_path / "bool_named.h5"
    with h5py.File(path, "w") as hfile:
        hfile["bool_t"] = h5py.enum_dtype({"FALSE": 0, "TRUE": 1}, basetype="i1")
        hfile["bool2_t"] = h5py.enum_dtype({"TRUE": 1, "FALSE": 0}, basetype="i1")
        hfile["other_t"] = h5py.enum_dtype({"NO": 0, "YES": 1}, basetype="i1")

    with h5py.File(path, "r") as hfile, pyfive.File(path) as pfile:
        bool_t = pfile["bool_t"]
        assert bool_t.dtype == np.dtype("bool")
        assert bool_t.dtype == hfile["bool_t"].dtype
        assert str(bool_t) == str(hfile["bool_t"])
        assert isinstance(bool_t.id, pyfive.h5t.TypeEnumID)
        assert bool_t.id.metadata is None
        assert pfile["other_t"].id.metadata == {"enum": {"NO": 0, "YES": 1}}
        assert bool_t.id.enum_nameof(1) == "TRUE"
        assert bool_t.id.enum_nameof(0) == "FALSE"
        assert bool_t.id.enum_valueof("FALSE") == 0
        assert bool_t.id == pfile["bool2_t"].id
        assert bool_t.id != pfile["other_t"].id


def test_bool_enum_variants_and_non_bool_enums(tmp_path):
    path = tmp_path / "bool_enum_variants.h5"
    bool_cases = [
        ("i1_ft", "i1", {"FALSE": 0, "TRUE": 1}),
        ("u1_ft", "u1", {"FALSE": 0, "TRUE": 1}),
        ("i1_tf_order", "i1", {"TRUE": 1, "FALSE": 0}),
    ]
    non_bool_cases = [
        ("i1_swapped", "i1", {"FALSE": 1, "TRUE": 0}),
        ("i1_two", "i1", {"FALSE": 0, "TRUE": 2}),
        ("i1_lower", "i1", {"false": 0, "true": 1}),
        ("i1_extra", "i1", {"FALSE": 0, "TRUE": 1, "MAYBE": 2}),
        ("i1_yes_no", "i1", {"NO": 0, "YES": 1}),
        ("i1_single", "i1", {"FALSE": 0}),
        ("i2_ft", "i2", {"FALSE": 0, "TRUE": 1}),
    ]

    with h5py.File(path, "w") as hfile:
        for name, base, mapping in bool_cases + non_bool_cases:
            dt = h5py.enum_dtype(mapping, basetype=base)
            hfile.create_dataset(name, data=np.array([0, 1], dtype=dt))

    with pyfive.File(path) as pfile:
        for name, _, _ in bool_cases:
            dset = pfile[name]
            assert dset.dtype == np.dtype("bool")
            assert pyfive.check_enum_dtype(dset.dtype) is None
            assert_array_equal(dset[...], np.array([False, True]))

        for name, base, mapping in non_bool_cases:
            dset = pfile[name]
            assert dset.dtype == np.dtype(base)
            assert pyfive.check_enum_dtype(dset.dtype) == mapping
            assert_array_equal(dset[...], np.array([0, 1], dtype=base))
