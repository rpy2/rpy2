"""
This module is currently primarily intended to be used as a script.
It will print information about the rpy2's environment (Python version,
R version, rpy2 version, etc...).
"""

import argparse
import enum
import locale
import logging
import os
import shlex
import subprocess
import sys
from typing import Optional
import warnings

logger = logging.getLogger(__name__)

if sys.maxsize > 2**32:
    r_version_folder = 'x64'
else:
    r_version_folder = 'i386'

ENVVAR_CFFI_TYPE: str = 'RPY2_CFFI_MODE'
ENVVAR_RLIB_LINK_MODE: str = 'RPY2_RLIB_LINK_MODE'
ENVVAR_LINUX_SONAME_FALLBACK: str = 'RPY2_LINUX_SONAME_FALLBACK'
ENCODING_LOCALE = locale.getpreferredencoding()
ENCODING_SYS = sys.getdefaultencoding()


class CFFI_MODE(enum.Enum):
    API = 'API'
    ABI = 'ABI'
    BOTH = 'BOTH'
    ANY = 'ANY'


class RLIB_LINK_MODE(enum.Enum):
    DYNAMIC = 'DYNAMIC'
    FIXED = 'FIXED'


def get_cffi_mode(default=CFFI_MODE.ANY):
    cffi_mode = os.environ.get(ENVVAR_CFFI_TYPE, '')
    res = None
    if cffi_mode:
        for m in (CFFI_MODE.API, CFFI_MODE.ABI,
                  CFFI_MODE.BOTH, CFFI_MODE.ANY):
            if cffi_mode.upper() == m.value:
                res = m
                break
    else:
        res = default
    if res is None:
        raise ValueError(
            f'Invalid cffi mode: {cffi_mode}'
        )
    logger.info(f'cffi mode is {res}')
    return res


def _parse_bool_envvar(envvar: str, default: bool) -> bool:
    raw = os.environ.get(envvar, '').strip()
    if not raw:
        return default
    lowered = raw.lower()
    if lowered in ('1', 'true'):
        return True
    if lowered in ('0', 'false'):
        return False
    raise ValueError(f'Invalid value for {envvar}: {raw}')


def get_rlib_link_mode(
    default: RLIB_LINK_MODE = RLIB_LINK_MODE.DYNAMIC,
) -> RLIB_LINK_MODE:
    """Resolve whether API mode links libR with a fixed path or dynamically.

    Controlled at build time by the environment variable
    ``RPY2_RLIB_LINK_MODE`` (``DYNAMIC`` or ``FIXED``, case-insensitive).
    Defaults to ``RLIB_LINK_MODE.DYNAMIC`` (portable POSIX build resolving
    ``libR`` dynamically at runtime without recording an absolute path or
    rpath). Set ``RPY2_RLIB_LINK_MODE=FIXED`` to restore the legacy build
    linking directly against ``libR`` with ``-Wl,-rpath``.
    """
    mode = os.environ.get(ENVVAR_RLIB_LINK_MODE, '').strip()
    res: Optional[RLIB_LINK_MODE] = None
    if not mode:
        res = default
    else:
        for m in (RLIB_LINK_MODE.DYNAMIC, RLIB_LINK_MODE.FIXED):
            if mode.upper() == m.value:
                res = m
                break
    if res is None:
        raise ValueError(
            f'Invalid value for {ENVVAR_RLIB_LINK_MODE}: {mode}'
        )
    logger.info(f'rlib link mode is {res}')
    return res


def get_linux_soname_fallback(default: bool = True) -> bool:
    """Return whether the glibc link_map SONAME fallback is enabled.

    Controlled by the environment variable ``RPY2_LINUX_SONAME_FALLBACK``.
    When unset or empty, returns ``default`` (``True``). Accepted values
    (case-insensitive): ``1``/``true`` to enable, ``0``/``false`` to disable.
    """
    return _parse_bool_envvar(ENVVAR_LINUX_SONAME_FALLBACK, default=default)


def assert_python_version():
    if not (sys.version_info[0] >= 3 and sys.version_info[1] >= 10):
        msg = 'Python >=3.10 is required to run rpy2'
        logger.error(msg)
        raise RuntimeError(msg)


def r_version_from_subprocess():
    cmd = ('R', '--version')
    logger.debug('Looking for R version with: {}'.format(' '.join(cmd)))
    try:
        tmp = subprocess.check_output(cmd,
                                      stderr=subprocess.STDOUT)
    except Exception as e:  # FileNotFoundError, WindowsError, etc
        logger.error(f'Unable to determine the R version: {e}')
        return None
    r_version = tmp.decode(ENCODING_LOCALE, 'ignore').splitlines()
    if r_version[0].startswith('WARNING'):
        r_version = r_version[1]
    else:
        r_version = r_version[0].strip()
    logger.info(f'R version found: {r_version}')
    return r_version


def r_home_from_subprocess() -> Optional[str]:
    """Return the R home directory from calling 'R RHOME'."""
    cmd = ('R', 'RHOME')
    logger.debug('Looking for R home with: {}'.format(' '.join(cmd)))
    tmp = subprocess.check_output(cmd, universal_newlines=True)
    # may raise FileNotFoundError, WindowsError, etc
    r_home = tmp.splitlines()
    if r_home[0].startswith('WARNING'):
        res = r_home[1]
    else:
        res = r_home[0].strip()
    return res


# TODO: move all Windows all code into an os-specific module ?
def r_home_from_registry() -> Optional[str]:
    """Return the R home directory from the Windows Registry."""
    from packaging.version import Version
    try:
        import winreg  # type: ignore
    except ImportError:
        import _winreg as winreg  # type: ignore
    # There are two possible locations for RHOME in the registry
    # We prefer the user installation (which the user has more control
    # over). Thus, HKEY_CURRENT_USER is the first item in the list and
    # the for-loop breaks at the first hit.
    for w_hkey in [
            winreg.HKEY_CURRENT_USER,  # type: ignore
            winreg.HKEY_LOCAL_MACHINE  # type: ignore
    ]:
        try:
            with winreg.OpenKeyEx(  # type:ignore
                    w_hkey, 'Software\\R-core\\R'
            ) as hkey:

                # >v4.x.x: grab the highest version installed
                def get_version(i):
                    try:
                        return Version(winreg.EnumKey(hkey, i))
                    except Exception:
                        return None

                latest = max(
                    (
                        v for v in (
                            get_version(i) for i in range(
                                winreg.QueryInfoKey(hkey)[0]  # type: ignore
                            )
                        )
                        if v is not None
                    )
                )

                with winreg.OpenKeyEx(  # type: ignore
                        hkey, f'{latest}'
                ) as subkey:
                    r_home = winreg.QueryValueEx(  # type: ignore
                        subkey, "InstallPath"
                    )[0]

                # check for an earlier version
                if not r_home:
                    r_home = winreg.QueryValueEx(  # type: ignore
                        hkey, 'InstallPath'
                    )[0]
        except Exception:  # FileNotFoundError, WindowsError, OSError, etc.
            pass
        else:
            # Break the loop, because we have a hit.
            break
    else:
        # for-loop did not break - RHOME is unknown.
        logger.error('Unable to determine R home.')
        r_home = None
    return r_home


def r_ld_library_path_from_subprocess(r_home: str) -> str:
    """Get the LD_LIBRARY_PATH settings added by R."""
    cmd = (os.path.join(r_home, 'bin', 'Rscript'),
           '-e',
           'cat(Sys.getenv("LD_LIBRARY_PATH"))')
    logger.debug('Looking for LD_LIBRARY_PATH with: {}'.format(' '.join(cmd)))
    try:
        r_lib_path = subprocess.check_output(cmd,
                                             universal_newlines=True,
                                             stderr=subprocess.PIPE)
        logger.info(f'R library path: {r_lib_path}')
    except Exception as e:  # FileNotFoundError, WindowsError, etc.
        logger.error(f'Unable to determine R library path: {e}')
        r_lib_path = ''
    logger.info(f'LD_LIBRARY_PATH: {r_lib_path}')
    return r_lib_path


def get_rlib_rpath(r_home: str) -> str:
    """Get the path for the R shared library/libraries."""
    lib_path = os.path.join(r_home, get_r_libnn(r_home))
    return lib_path


# TODO: Does r_ld_library_path_from_subprocess() supersed this?
def get_rlib_path(r_home: str, system: str) -> str:
    """Get the path for the R shared library."""
    if system == 'FreeBSD' or system == 'Linux':
        lib_path = os.path.join(r_home, 'lib', 'libR.so')
    elif system == 'Darwin':
        lib_path = os.path.join(r_home, 'lib', 'libR.dylib')
    elif system == 'Windows':
        # R >= 4.2 on Windows dropped bin/x64; R.dll lives in bin/ directly.
        # Try the architecture-specific subdirectory first for R <= 4.1 compat.
        arch_dir = os.path.join(r_home, 'bin', r_version_folder)
        bin_dir = os.path.join(r_home, 'bin')
        libpath_dir = arch_dir if os.path.isdir(arch_dir) else bin_dir
        os.environ['PATH'] = os.pathsep.join(
            (os.environ['PATH'], libpath_dir)
        )
        lib_path = os.path.join(libpath_dir, 'R.dll')
    else:
        raise ValueError(
            'The system {system} is currently not supported.'
            .format(system=system)
        )
    return lib_path


def get_r_home() -> Optional[str]:
    """Get R's home directory (aka R_HOME).

    If an environment variable R_HOME is found it is returned,
    and if none is found it is trying to get it from an R executable
    in the PATH. On Windows, a third last attempt is made by trying
    to obtain R_HOME from the registry. If all attempt are unfruitful,
    None is returned.
    """

    r_home = os.environ.get('R_HOME')

    if not r_home:
        try:
            r_home = r_home_from_subprocess()
        except Exception as e:
            if os.name == 'nt':
                r_home = r_home_from_registry()
            if r_home is None:
                logger.error(f'Unable to determine R home: {e}')

    logger.info(f'R home found: {r_home}')
    return r_home


def get_r_exec(r_home: str) -> str:
    """Get the path of the R executable/binary.

    :param: R HOME directory
    :return: Path to the R executable/binary"""

    if os.name == 'nt':
        # R >= 4.2 on Windows dropped the bin/x64 subdirectory.
        # Try the architecture-specific path first for R <= 4.1 compat.
        if sys.maxsize > 2**32:
            r_exec_arch = os.path.join(r_home, 'bin', 'x64', 'R.exe')
            if os.path.exists(r_exec_arch):
                r_exec = r_exec_arch
            else:
                r_exec = os.path.join(r_home, 'bin', 'R.exe')
        else:
            r_exec = os.path.join(r_home, 'bin', 'R.exe')
    else:
        r_exec = os.path.join(r_home, 'bin', 'R')
    logger.info(f'R exec path: {r_exec}')
    return r_exec


def _get_r_cmd_config(r_home: str, about: str, allow_empty=False):
    """Get the output of calling 'R CMD CONFIG <about>'.

    :param r_home: R HOME directory
    :param about: argument passed to the command line 'R CMD CONFIG'
    :param allow_empty: allow the output to be empty
    :return: a tuple (lines of output)"""
    r_exec = get_r_exec(r_home)
    cmd = (r_exec, 'CMD', 'config', about)
    logger.debug('Looking for R CONFIG with: {}'.format(' '.join(cmd)))
    output = subprocess.check_output(
        cmd,
        universal_newlines=True
    )
    output_lst = output.encode(ENCODING_LOCALE).decode(ENCODING_SYS).splitlines()
    # Twist if 'R RHOME' spits out a warning
    if output_lst[0].startswith('WARNING'):
        msg = 'R emitting a warning: {}'.format(output_lst[0])
        warnings.warn(msg)
        logger.debug(msg)
        res = output_lst[1:]
    else:
        res = output_lst
    logger.debug(res)
    return res


def get_r_libnn(r_home: str):
    return _get_r_cmd_config(r_home, 'LIBnn',
                             allow_empty=False)[0]


_R_LIBS = ('LAPACK_LIBS', 'BLAS_LIBS')
_R_FLAGS = ('--ldflags', '--cppflags')


def get_r_flags(r_home: str, flags: str):
    """Get the parsed output of calling 'R CMD CONFIG <about>'.

    Returns a tuple (parsed_args, unknown_args), with parsed_args
    having the attribute `l`, 'L', and 'I'."""

    assert flags in _R_FLAGS

    parser = argparse.ArgumentParser()
    parser.add_argument('-I', action='append')
    parser.add_argument('-L', action='append')
    parser.add_argument('-l', action='append')

    res = shlex.split(
        ' '.join(
            _get_r_cmd_config(r_home, flags,
                              allow_empty=False)))
    return parser.parse_known_args(res)


def get_r_libs(r_home: str, libs: str):
    assert libs in _R_LIBS

    parser = argparse.ArgumentParser()
    parser.add_argument('-I', action='append')
    parser.add_argument('-L', action='append')
    parser.add_argument('-l', action='append')

    res = shlex.split(
        ' '.join(
            _get_r_cmd_config(r_home, libs,
                              allow_empty=False)))
    return parser.parse_known_args(res)


class CExtensionOptions(object):
    """Options to compile C extensions."""

    def __init__(self):
        self.extra_link_args = []
        self.extra_compile_args = ['-std=c99']
        self.include_dirs = []
        self.libraries = []
        self.library_dirs = []

    def add_include(self, args, unknown):
        """Add include directories.

        :param args: args as returned by get_r_flags().
        :param unknown: unknown arguments a returned by get_r_flags()."""
        if args.I is None:
            warnings.warn('No include specified')
        else:
            self.include_dirs.extend(args.I)
        self.extra_compile_args.extend(unknown)

    def add_lib(self, args, unknown, ignore=('R', )):
        """Add libraries.

        :param args: args as returned by get_r_flags().
        :param unknown: unknown arguments a returned by get_r_flags()."""
        if args.L is None:
            if args.l is None:
                # hmmm... no libraries at all
                warnings.warn('No libraries as -l arguments to the compiler.')
            else:
                self.libraries.extend([x for x in args.l if x not in ignore])
        else:
            self.library_dirs.extend(args.L)
            self.libraries.extend(args.l)
        self.extra_link_args.extend(unknown)


def _make_bold_unix(text):
    return '%s%s%s' % ('\033[1m', text, '\033[0m')


def _make_bold_win32(text):
    return text


def iter_info():

    make_bold = _make_bold_win32 if os.name == 'nt' else _make_bold_unix

    yield make_bold('CFFI extension type')
    import importlib.util
    for cffi_type in ('abi', 'api'):
        rinterface_cffi_spec = importlib.util.find_spec(
            f'_rinterface_cffi_{cffi_type}'
        )
        yield (f'  {cffi_type.upper()}: '
               f'{"PRESENT" if rinterface_cffi_spec else "ABSENT"}')
    yield f'  Environment variable: {ENVVAR_CFFI_TYPE}={get_cffi_mode().value}'
    try:
        import rpy2.rinterface_lib.openrlib
        yield f'  Loaded: {rpy2.rinterface_lib.openrlib.cffi_mode}'
    except ImportError:
        yield '  Loaded: **Error importing rpy2.rinterface_lib.openrlib**'

    yield make_bold('rpy2 version:')

    try:
        # TODO: the repeated import is needed, without which Python
        #   raises an UnboundLocalError (local variable referenced before
        #   assignment).
        import rpy2.rinterface  # noqa: F811
        yield f'rpy2.rinterface: {rpy2.rinterface_lib.__version__}'
    except ImportError:
        yield 'rpy2.rinterface cannot be imported'

    yield make_bold('Python version:')
    yield sys.version

    yield make_bold("Looking for R's HOME:")

    r_home = os.environ.get('R_HOME')
    yield f'  Environment variable R_HOME: {r_home}'

    r_home_default = None
    if os.name == 'nt':
        r_home_default = r_home_from_registry()
        yield f'  InstallPath in the registry: {r_home_default}'
        r_user = os.environ.get('R_USER')
        yield f'  Environment variable R_USER: {r_user}'
    else:
        try:
            r_home_default = r_home_from_subprocess()
        except Exception as e:
            logger.error(f'Unable to determine R home: {e}')
        yield f'  Calling `R RHOME`: {r_home_default}'

    yield (
        '  Environment variable R_LIBS_USER: %s'
        % os.environ.get('R_LIBS_USER')
    )

    if r_home is not None and r_home_default is not None:
        if os.path.abspath(r_home) != r_home_default:
            yield ('    Warning: The environment variable R_HOME '
                   'differs from the default R in the PATH.')
    else:
        if r_home_default is None:
            yield ('    Warning: There is no R in the PATH and no '
                   'R_HOME defined.')
        else:
            r_home = r_home_default

    # not applicable for Windows
    if os.name != 'nt':
        yield make_bold("R's value for LD_LIBRARY_PATH:")
        if r_home is None:
            yield '  *** undefined when not R home can be determined'
        else:
            yield f'  {r_ld_library_path_from_subprocess(r_home)}'

    try:
        import rpy2.rinterface_lib.openrlib
        rlib_status = 'OK'
    except ImportError as ie:
        try:
            import rpy2
            rlib_status = '*** Error while loading: %s ***' % str(ie)
        except ImportError:
            rlib_status = '*** rpy2 is not installed'
    except OSError as ose:
        rlib_status = str(ose)

    yield make_bold("R version:")
    yield '  In the PATH: %s' % r_version_from_subprocess()
    yield '  Loading R library from rpy2: %s' % rlib_status

    r_libs = os.environ.get('R_LIBS')
    yield make_bold('Additional directories to load R packages from:')
    yield f'  {r_libs}'

    yield make_bold('C extension compilation:')
    c_ext = CExtensionOptions()
    if r_home is None:
        yield ('    Warning: R cannot be found, so no compilation flags '
               'can be extracted.')
    else:
        try:
            c_ext.add_lib(*get_r_flags(r_home, '--ldflags'))
            c_ext.add_include(*get_r_flags(r_home, '--cppflags'))
            yield '  include:'
            yield '    %s' % c_ext.include_dirs
            yield '  libraries:'
            yield '    %s' % c_ext.libraries
            yield '  library_dirs:'
            yield '    %s' % c_ext.library_dirs
            yield '  extra_compile_args:'
            yield '    %s' % c_ext.extra_compile_args
            yield '  extra_link_args:'
            yield '    %s' % c_ext.extra_link_args
        except subprocess.CalledProcessError:
            yield ('    Warning: Unable to get R compilation flags.')
            if os.name == 'nt':
                yield (
                    '    On Windows "make" and "sh" (in the R dev tools) '
                    'are needed.'
                )

    yield '  Directory for the R shared library:'
    try:
        yield f'    {get_r_libnn(r_home)}'
    except subprocess.CalledProcessError:
        yield ('    Warning: Unable to get path for R shared library.')


def set_default_logging():
    logformatter = logging.Formatter('%(name)s: %(message)s')
    loghandler = logging.StreamHandler()
    loghandler.setFormatter(logformatter)
    logger.addHandler(loghandler)
