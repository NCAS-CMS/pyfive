"""Make a file with datasets whose dataspace is NULL (H5S_NULL)."""

import sys

import h5py
import numpy as np


def main(path):
    with h5py.File(path, "w") as hfile:
        # a dataset with a NULL dataspace has no shape and holds no data
        hfile.create_dataset("null_ds", dtype="i4")
        # neighbours that must keep working
        hfile.create_dataset("empty_ds", data=np.zeros((0,), dtype="i4"))
        hfile.create_dataset("scalar_ds", data=np.float64(1.5))
        group = hfile.create_group("grp")
        group.create_dataset("null_inner", dtype="f8")


if __name__ == "__main__":
    main(sys.argv[1])
