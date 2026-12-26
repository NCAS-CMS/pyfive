"""Utility interceptor."""

import inspect
import io
import logging
import os

logger = logging.getLogger(__name__)


def unwrap_file_handle(fh):
    """Return the underlying file handle for diagnostics and capability checks."""
    unwrapped = fh
    while True:
        next_fh = getattr(unwrapped, "fh", getattr(unwrapped, "_fh", None))
        if next_fh is None or next_fh is unwrapped:
            return unwrapped
        unwrapped = next_fh


class Interceptor:
    """Intercepts file-io and logs what is going on.

    Used in debugging file reading issues and optimisation.
    """

    def __init__(self, fh, activated=True):
        self._fh = fh
        self.activated = activated

    def seek(self, offset, whence=0):
        """Seek."""
        if self.activated:
            caller = inspect.currentframe().f_back
            if caller is not None:
                func = caller.f_code.co_name
                fname = caller.f_code.co_filename
                lineno = caller.f_lineno
            else:
                func, fname, lineno = "<module>", "<unknown>", 0
            print(f"seek: {offset}, {whence} (called from {func})")
        return self._fh.seek(offset, whence)

    def read(self, size=-1):
        """Read."""
        if self.activated:
            caller = inspect.currentframe().f_back
            if caller is not None:
                func = caller.f_code.co_name
                fname = caller.f_code.co_filename
                lineno = caller.f_lineno
            else:
                func, fname, lineno = "<module>", "<unknown>", 0
            pos = self._fh.tell()
            print(f"read: {size} bytes at {pos} (called from {func})")
        return self._fh.read(size)


class _LocalReader(io.RawIOBase):
    """Read from an open local file without moving its shared seek position."""

    def __init__(self, fh):
        # The duplicate survives a concurrent close of the parent file.
        self._file = io.FileIO(os.dup(fh.fileno()), "rb")
        self._pos = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def close(self):
        if hasattr(self, "_file"):
            self._file.close()
        super().close()

    def fileno(self):
        return self._file.fileno()

    def tell(self):
        return self._pos

    def seek(self, offset, whence=os.SEEK_SET):
        if whence == os.SEEK_CUR:
            offset += self._pos
        elif whence == os.SEEK_END:
            offset += os.fstat(self.fileno()).st_size
        elif whence != os.SEEK_SET:
            raise ValueError("Invalid whence")
        if offset < 0:
            raise ValueError("Negative seek position")
        self._pos = offset
        return self._pos

    def readinto(self, buffer):
        data = os.pread(self.fileno(), len(buffer), self._pos)
        buffer[: len(data)] = data
        self._pos += len(data)
        return len(data)


class HDF5OffsetWrapper:
    """Expose an HDF5 file view whose logical offset 0 starts at base_address."""

    def __init__(self, fh, base_address: int):
        self._fh = fh
        self.base_address = base_address

    def __getattr__(self, name: str):
        """Return attributes from the underlying file handle."""
        return getattr(self._fh, name)

    def seek(self, offset: int, whence: int = 0) -> int:
        """Seek in the HDF5-relative address space."""
        if whence == 0:
            position = self._fh.seek(offset + self.base_address, whence)
            return position - self.base_address
        position = self._fh.seek(offset, whence)
        return position - self.base_address

    def read(self, size: int = -1) -> bytes:
        """Read from the current HDF5-relative offset."""
        return self._fh.read(size)

    def tell(self) -> int:
        """Return the current HDF5-relative file position."""
        return self._fh.tell() - self.base_address

    def close(self):
        """Close the underlying file."""
        self._fh.close()


class MetadataBufferingWrapper:
    """
    Wraps a file-like object to eagerly buffer metadata from S3 or remote sources.

    On first use, reads a large chunk of data into memory. Subsequent reads
    hit the buffer first, reducing network calls for scattered metadata reads.
    """

    def __init__(self, fh, buffer_size: int = 1):
        """
        Initialize wrapper.

        Parameters
        ----------
        fh : file-like
            Original file handle (S3File or similar)
        buffer_size : int
            Size of metadata buffer to read upfront (MiB, default=1MiB)
        """
        MB = 2**20
        self.fh = fh
        self.buffer_size = buffer_size * MB
        self.buffer = None
        self.buffer_start = 0
        self.position = 0
        self._is_closed = False

    @property
    def closed(self) -> bool:
        """Return whether file is closed."""
        return self._is_closed

    @property
    def fs(self):
        """Return underlying filesystem if available."""
        return getattr(self.fh, "fs", None)

    @property
    def path(self):
        """Return underlying file path if available."""
        return getattr(self.fh, "path", None)

    def __getattr__(self, name: str):
        """Return attributes from underlying file handle for any attributes not defined on wrapper."""
        return getattr(self.fh, name)

    def _ensure_buffer(self):
        """Eagerly read metadata buffer on first access."""
        if self.buffer is None:
            self.fh.seek(0)
            data = self.fh.read(self.buffer_size)
            self.buffer = io.BytesIO(data)
            self.buffer_start = 0
            logger.info(
                "[pyfive] Eagerly buffered %d bytes of metadata from remote file",
                len(data),
            )

    def seek(self, offset: int, whence: int = 0) -> int:
        """Seek to position."""
        if whence == 0:  # SEEK_SET
            self.position = offset
        elif whence == 1:  # SEEK_CUR
            self.position += offset
        elif whence == 2:  # SEEK_END
            # For remote files, we might not know the end
            self.fh.seek(offset, whence)
            self.position = self.fh.tell()
        return self.position

    def read(self, size: int = -1) -> bytes:
        """Read from buffer or fall through to original fh."""

        # ensure buffer makes sure that self.buffer is not None, so we can safely call methods on it
        self._ensure_buffer()

        # Calculate buffer bounds
        buffer_end = self.buffer_start + self.buffer.getbuffer().nbytes  # type: ignore[attr-defined]

        # If read is within buffer, serve from buffer
        if self.position >= self.buffer_start and self.position < buffer_end:
            # Position within buffer
            offset_in_buffer = self.position - self.buffer_start
            self.buffer.seek(offset_in_buffer)  # type: ignore[attr-defined]

            if size == -1:
                data = self.buffer.read()  # type: ignore[attr-defined]
            else:
                data = self.buffer.read(size)  # type: ignore[attr-defined]

            self.position += len(data)

            # If we didn't read enough and are at buffer end, fall through to fh
            if size != -1 and len(data) < size and self.position >= buffer_end:
                self.fh.seek(self.position)
                additional = self.fh.read(size - len(data))
                data += additional
                self.position += len(additional)

            return data
        else:
            # Read is beyond buffer or before buffer, use original fh
            logger.debug(
                "[pyfive] Read at position %d is outside buffer bounds (%d-%d), reading from original file handle",
                self.position,
                self.buffer_start,
                buffer_end,
            )
            self.fh.seek(self.position)
            data = self.fh.read(size)
            self.position += len(data)
            return data

    def tell(self) -> int:
        """Return current position."""
        return self.position

    def close(self):
        """Close underlying file."""
        self._is_closed = True
        if self.buffer is not None:
            self.buffer.close()
        self.fh.close()
