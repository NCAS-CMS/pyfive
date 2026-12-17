"""Test that closing a partially initialised File is safe (issue #306)."""

import gc
import os
import sys

import pytest

import pyfive

DIRNAME = os.path.dirname(__file__)
EARLIEST_HDF5_FILE = os.path.join(DIRNAME, "data", "earliest.hdf5")


def test_failed_init_does_not_emit_unraisable(monkeypatch):
    """A failed File.__init__ must not raise a secondary error on cleanup."""
    unraisable = []
    monkeypatch.setattr(sys, "unraisablehook", unraisable.append)

    with pytest.raises(NotImplementedError):
        pyfive.File(EARLIEST_HDF5_FILE, mode="w")
    gc.collect()

    assert unraisable == []


def test_close_on_partially_initialised_file():
    """close() works when __init__ did not get as far as setting attributes."""
    f = pyfive.File.__new__(pyfive.File)
    f.close()


def test_close_still_closes_opened_file():
    f = pyfive.File(EARLIEST_HDF5_FILE)
    fh = f._fh
    f.close()
    assert fh.closed
