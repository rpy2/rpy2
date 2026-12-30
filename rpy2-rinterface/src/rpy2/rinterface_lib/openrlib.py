import ctypes
import functools
import logging
import os
import platform
import sys
import threading
import typing
import warnings
import rpy2.situation
from rpy2.rinterface_lib import ffi_proxy

logger = logging.getLogger(__name__)

cffi_mode_request = rpy2.situation.get_cffi_mode()

# TODO: Separate the functions in the module from the side-effect of
# finding R_HOME and opening the shared library.
R_HOME = rpy2.situation.get_r_home()

if os.name == 'nt':
    if R_HOME is not None:
        try:
            for libpath in rpy2.situation.get_r_flags(R_HOME, '--ldflags')[0].L:
                os.add_dll_directory(libpath)  # type: ignore[attr-defined]
        except rpy2.situation.subprocess.CalledProcessError:
            # R CMD config is unavailable (Rtools not installed).
            # Build candidate directory paths for the R DLL.
            # R >= 4.2 on Windows merged bin/x64 into bin/, so check both.
            if platform.machine().lower() == "arm64":
                candidate_dirs = [
                    os.path.join(R_HOME, "bin", "arm64"),
                    os.path.join(R_HOME, "bin"),
                ]
            elif sys.maxsize > 2**32:
                candidate_dirs = [
                    os.path.join(R_HOME, "bin", "x64"),
                    os.path.join(R_HOME, "bin"),
                ]
            else:
                candidate_dirs = [
                    os.path.join(R_HOME, "bin", "i386"),
                    os.path.join(R_HOME, "bin"),
                ]
            for libpath in candidate_dirs:
                if os.path.isdir(libpath):
                    os.add_dll_directory(libpath)  # type: ignore[attr-defined]
                    break
    else:
        logging.warning('R_HOME is None.')
else:
    LD_LIBRARY_PATH = (
        rpy2.situation.r_ld_library_path_from_subprocess(R_HOME)
        if R_HOME is not None
        else ''
    )

_RTLD_DI_LINKMAP = 2
_RTLD_NOLOAD = 4


class _LinkMap(ctypes.Structure):
    """Prefix of glibc's ``struct link_map`` from ``<link.h>``."""

    _fields_ = [
        ('l_addr', ctypes.c_void_p),
        ('l_name', ctypes.c_void_p),
    ]


def _is_glibc_linux() -> bool:
    """Return True only on Linux running against GNU libc (glibc)."""
    return (
        sys.platform.startswith('linux')
        and platform.libc_ver()[0] == 'glibc'
    )


def _dir_in_ld_library_path(lib_dir: str) -> bool:
    """Return True if ``lib_dir`` is already listed in ``LD_LIBRARY_PATH``."""
    ld_path = os.environ.get('LD_LIBRARY_PATH', '')
    if not ld_path:
        return False
    real_target = os.path.realpath(lib_dir)
    for entry in ld_path.split(os.pathsep):
        if entry and os.path.realpath(entry) == real_target:
            return True
    return False


def _rlib_already_resolvable_by_soname(
    handle: ctypes.CDLL,
    lib_path: str,
) -> bool:
    """Check whether glibc already matches bare ``libR.so`` to ``handle``."""
    try:
        for lib_name in (None, 'libdl.so.2'):
            try:
                dl = ctypes.CDLL(lib_name)
                dlopen = dl.dlopen
                dlopen.argtypes = [ctypes.c_char_p, ctypes.c_int]
                dlopen.restype = ctypes.c_void_p
                if dlopen(b'libR.so', _RTLD_NOLOAD) == handle._handle:
                    return True
                break
            except (OSError, AttributeError):
                continue
    except Exception:
        pass
    for sys_candidate in (
        '/lib/libR.so',
        '/usr/lib/libR.so',
        '/lib64/libR.so',
        '/usr/lib64/libR.so',
    ):
        try:
            if os.path.exists(sys_candidate) and os.path.samefile(
                sys_candidate, lib_path
            ):
                return True
        except OSError:
            continue
    return False


def _register_linux_soname(handle: ctypes.CDLL, soname: str) -> bool:
    """Register a bare SONAME on a glibc ``struct link_map`` via ``dlinfo``.

    R on Linux commonly builds ``libR.so`` (and ``libRblas.so`` /
    ``libRlapack.so``) without a ``DT_SONAME`` ELF header, while R's compiled
    packages declare ``DT_NEEDED: libR.so`` without an rpath. Updating
    ``link_map->l_name`` to a ``strdup``-allocated bare SONAME allows glibc's
    ``_dl_name_match_p`` to match the in-memory library without requiring
    ``LD_LIBRARY_PATH`` before Python starts.
    """
    if not _is_glibc_linux() or not getattr(handle, '_handle', None):
        return False

    dlinfo = None
    for lib_name in (None, 'libdl.so.2'):
        try:
            dl = ctypes.CDLL(lib_name)
            fn = dl.dlinfo
            fn.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
            fn.restype = ctypes.c_int
            dlinfo = fn
            break
        except (OSError, AttributeError):
            continue
    if dlinfo is None:
        return False

    try:
        libc = ctypes.CDLL(None)
        strdup = libc.strdup
        strdup.argtypes = [ctypes.c_char_p]
        strdup.restype = ctypes.c_void_p

        lm_ptr = ctypes.POINTER(_LinkMap)()
        rc = dlinfo(handle._handle, _RTLD_DI_LINKMAP, ctypes.byref(lm_ptr))
        if rc != 0 or not lm_ptr:
            return False

        dup_name = strdup(soname.encode('utf-8'))
        if not dup_name:
            return False
        lm_ptr.contents.l_name = dup_name
        return True
    except (OSError, AttributeError):
        return False


def _warn_soname_fallback(lib_dir: str) -> None:
    msg = (
        f'Falling back to registering glibc link_map SONAMEs for R shared '
        f'libraries in "{lib_dir}" because LD_LIBRARY_PATH does not include '
        f'that directory. Set LD_LIBRARY_PATH before starting Python to avoid '
        f'this fallback, or set '
        f'{rpy2.situation.ENVVAR_LINUX_SONAME_FALLBACK}=0 to disable it.'
    )
    warnings.warn(msg, RuntimeWarning, stacklevel=3)
    logger.warning(msg)


def _load_and_register_sibling_lib(
    lib_dir: str,
    soname: str,
    dlopen_mode: int,
) -> typing.Optional[ctypes.CDLL]:
    path = os.path.join(lib_dir, soname)
    if not os.path.exists(path):
        return None
    try:
        handle = ctypes.CDLL(path, mode=dlopen_mode)
    except OSError as ose:
        logger.debug(f'Unable to load sibling R library "{path}": {ose}')
        return None
    _register_linux_soname(handle, soname)
    return handle


def _preload_rlib(
    r_home: typing.Optional[str],
) -> typing.Optional[ctypes.CDLL]:
    """Preload R's shared library with ``RTLD_GLOBAL`` on POSIX systems.

    The API-mode CFFI extension is not linked directly against ``libR`` on
    POSIX platforms so that pre-compiled binaries do not record an absolute
    library path or build-time rpath. Preloading ``libR`` with ``RTLD_GLOBAL``
    exposes R's C API symbols before importing ``_rinterface_cffi_api``.
    """
    # If libR is already loaded in the global symbol namespace (e.g., Python
    # embedded inside R), reuse it without loading another copy.
    try:
        global_syms = ctypes.CDLL(None)
        if hasattr(global_syms, 'R_NilValue'):
            return global_syms
    except OSError:
        pass

    if r_home is None:
        logger.warning('R_HOME is None; unable to preload R shared library.')
        return None

    lib_path = rpy2.situation.get_rlib_path(r_home, platform.system())
    if lib_path is None:
        logger.warning('The R library path is None; unable to preload.')
        return None

    dlopen_mode = ctypes.RTLD_GLOBAL | getattr(os, 'RTLD_NOW', 0)
    lib_dir = os.path.dirname(lib_path)
    soname_fallback_enabled = (
        _is_glibc_linux() and rpy2.situation.get_linux_soname_fallback()
    )

    try:
        h_r = ctypes.CDLL(lib_path, mode=dlopen_mode)
    except OSError as ose:
        if not soname_fallback_enabled:
            logger.warning(
                f'Unable to preload R shared library "{lib_path}": {ose}'
            )
            return None
        _warn_soname_fallback(lib_dir)
        _load_and_register_sibling_lib(lib_dir, 'libRblas.so', dlopen_mode)
        try:
            h_r = ctypes.CDLL(lib_path, mode=dlopen_mode)
        except OSError as ose_retry:
            logger.warning(
                f'Unable to preload R shared library "{lib_path}" '
                f'after glibc SONAME fallback: {ose_retry}'
            )
            return None
        _register_linux_soname(h_r, 'libR.so')
        _load_and_register_sibling_lib(lib_dir, 'libRlapack.so', dlopen_mode)
        return h_r

    if (
        soname_fallback_enabled
        and not _dir_in_ld_library_path(lib_dir)
        and not _rlib_already_resolvable_by_soname(h_r, lib_path)
    ):
        _warn_soname_fallback(lib_dir)
        _register_linux_soname(h_r, 'libR.so')
        _load_and_register_sibling_lib(lib_dir, 'libRlapack.so', dlopen_mode)

    return h_r


_rlib_handle: typing.Optional[ctypes.CDLL] = None


def _import_cffi_api():
    """Import ``_rinterface_cffi_api``, preloading ``libR`` on POSIX if needed.

    When built with ``RPY2_RLIB_LINK_MODE=FIXED``, on Windows, or when ``libR``
    is already loaded in-process, the initial import succeeds directly without
    preloading. For portable POSIX builds (``RPY2_RLIB_LINK_MODE=DYNAMIC``),
    the initial import fails on an unresolved R symbol, after which
    ``_preload_rlib`` loads ``libR`` and the import is retried.
    """
    global _rlib_handle
    try:
        import _rinterface_cffi_api  # type: ignore
        return _rinterface_cffi_api
    except ModuleNotFoundError:
        raise
    except ImportError:
        if os.name == 'nt':
            raise
        _rlib_handle = _preload_rlib(R_HOME)
        if _rlib_handle is None:
            raise
        import _rinterface_cffi_api  # type: ignore
        return _rinterface_cffi_api


if cffi_mode_request == rpy2.situation.CFFI_MODE.API:
    _rinterface_cffi = _import_cffi_api()
    cffi_mode = rpy2.situation.CFFI_MODE.API
elif cffi_mode_request == rpy2.situation.CFFI_MODE.ABI:
    import _rinterface_cffi_abi as _rinterface_cffi  # type: ignore
    cffi_mode = rpy2.situation.CFFI_MODE.ABI
elif cffi_mode_request == rpy2.situation.CFFI_MODE.ANY:
    try:
        _rinterface_cffi = _import_cffi_api()
        cffi_mode = rpy2.situation.CFFI_MODE.API
    except ImportError as ie_api:
        logger.warning(
            f'Error importing in API mode: {repr(ie_api)}'
        )
        try:
            import _rinterface_cffi_abi as _rinterface_cffi  # type: ignore
            cffi_mode = rpy2.situation.CFFI_MODE.ABI
            logger.warning('Trying to import in ABI mode.')
        except ImportError as ie_abi:
            logger.error(f'Failed to import the API mode with "{ie_api}" '
                         'and unable to import the ABI mode.')
            raise ie_abi
else:
    raise ImportError(
        f'cffi mode requested invalid: {cffi_mode_request}'
    )
ffi = _rinterface_cffi.ffi

lock = threading.Lock()
rlock = threading.RLock()


def rlocked(function):
    """Decorator for coarse locking of access to the R API."""
    @functools.wraps(function)
    def wrap(*args, **kwargs):
        with rlock:
            return function(*args, **kwargs)
    return wrap


def _dlopen_rlib(r_home: typing.Optional[str]):
    """Open R's shared C library.

    This is only relevant in ABI mode."""
    if r_home is None:
        raise ValueError('r_home is None. '
                         'Try python -m rpy2.situation')
    lib_path = rpy2.situation.get_rlib_path(r_home, platform.system())
    if lib_path is None:
        raise ValueError('The library path cannot be None.')
    else:
        rlib = ffi.dlopen(lib_path)
    return rlib


if ffi_proxy.get_ffi_mode(_rinterface_cffi) == ffi_proxy.InterfaceType.API:
    rlib = _rinterface_cffi.lib
else:
    rlib = _dlopen_rlib(R_HOME)


# R macros and functions
def _get_symbol_or_fallback(symbol: str, fallback: typing.Any):
    """Get a cffi object from rlib, or the fallback if missing."""
    try:
        res = getattr(rlib, symbol)
    except (ffi.error, AttributeError):
        res = fallback
    return res


DATAPTR = rlib.DATAPTR


def _LOGICAL(x):
    return ffi.cast('int *', DATAPTR(x))


LOGICAL = rlib.LOGICAL


def _INTEGER(x):
    return ffi.cast('int *', DATAPTR(x))


INTEGER = rlib.INTEGER


def _RAW(x):
    return ffi.cast('Rbyte *', DATAPTR(x))


RAW = rlib.RAW


def _REAL(robj):
    return ffi.cast('double *', DATAPTR(robj))


REAL = rlib.REAL


def _COMPLEX(robj):
    return ffi.cast('Rcomplex *', DATAPTR(robj))


COMPLEX = rlib.COMPLEX


def _get_raw_elt_fallback(vec, i: int):
    return RAW(vec)[i]


RAW_ELT = _get_symbol_or_fallback('RAW_ELT',
                                  _get_raw_elt_fallback)


def _get_integer_elt_fallback(vec, i: int):
    return INTEGER(vec)[i]


INTEGER_ELT = _get_symbol_or_fallback('INTEGER_ELT',
                                      _get_integer_elt_fallback)


def _set_integer_elt_fallback(vec, i: int, value: int):
    INTEGER(vec)[i] = value


SET_INTEGER_ELT = _get_symbol_or_fallback('SET_INTEGER_ELT',
                                          _set_integer_elt_fallback)


def _get_logical_elt_fallback(vec, i: int):
    return LOGICAL(vec)[i]


LOGICAL_ELT = _get_symbol_or_fallback('LOGICAL_ELT',
                                      _get_logical_elt_fallback)


def _set_logical_elt_fallback(vec, i: int, value):
    LOGICAL(vec)[i] = value


SET_LOGICAL_ELT = _get_symbol_or_fallback('SET_LOGICAL_ELT',
                                          _set_logical_elt_fallback)


def _get_real_elt_fallback(vec, i: int):
    return REAL(vec)[i]


REAL_ELT = _get_symbol_or_fallback('REAL_ELT',
                                   _get_real_elt_fallback)


def _set_real_elt_fallback(vec, i: int, value: float):
    REAL(vec)[i] = value


SET_REAL_ELT = _get_symbol_or_fallback('SET_REAL_ELT',
                                       _set_real_elt_fallback)


def _get_complex_elt_fallback(vec, i: int):
    return COMPLEX(vec)[i]


COMPLEX_ELT = _get_symbol_or_fallback('COMPLEX_ELT',
                                      _get_complex_elt_fallback)


def SET_COMPLEX_ELT(vec, i: int, value: complex):
    COMPLEX(vec)[i].r = value.real
    COMPLEX(vec)[i].i = value.imag


# TODO: still useful or is it in the C API?
def _VECTOR_ELT(robj, i):
    return ffi.cast('SEXP *', DATAPTR(robj))[i]


def _PAIRLIST_PTR(robj):
    return ffi.cast('SEXP *', DATAPTR(robj))


def _VECTOR_PTR(robj):
    return ffi.cast('SEXP *', DATAPTR(robj))


def _STRING_VALUE(robj):
    return rlib.R_CHAR(
        rlib.Rf_asChar(robj)
    )
