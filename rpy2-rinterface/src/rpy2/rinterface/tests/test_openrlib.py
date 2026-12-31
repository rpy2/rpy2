import os
import platform
import shutil
import subprocess
import sys
import pytest

from rpy2.rinterface_lib import openrlib
import rpy2.rinterface
import rpy2.situation


def test_dlopen_invalid():
    with pytest.raises(ValueError):
        openrlib._dlopen_rlib(None)


@pytest.mark.parametrize(
    'val,expected',
    (
        (None, True),
        ('', True),
        ('1', True),
        ('true', True),
        ('TRUE', True),
        ('0', False),
        ('false', False),
        ('FALSE', False),
    ),
)
def test_get_linux_soname_fallback(monkeypatch, val, expected):
    if val is None:
        monkeypatch.delenv(
            rpy2.situation.ENVVAR_LINUX_SONAME_FALLBACK, raising=False
        )
    else:
        monkeypatch.setenv(rpy2.situation.ENVVAR_LINUX_SONAME_FALLBACK, val)
    assert rpy2.situation.get_linux_soname_fallback() is expected


@pytest.mark.parametrize('val', ('maybe', 'on', 'off', 'yes', 'no'))
def test_get_linux_soname_fallback_invalid(monkeypatch, val):
    monkeypatch.setenv(rpy2.situation.ENVVAR_LINUX_SONAME_FALLBACK, val)
    with pytest.raises(ValueError):
        rpy2.situation.get_linux_soname_fallback()


@pytest.mark.parametrize(
    'val,expected',
    (
        (None, rpy2.situation.RLIB_LINK_MODE.DYNAMIC),
        ('', rpy2.situation.RLIB_LINK_MODE.DYNAMIC),
        ('DYNAMIC', rpy2.situation.RLIB_LINK_MODE.DYNAMIC),
        ('dynamic', rpy2.situation.RLIB_LINK_MODE.DYNAMIC),
        ('FIXED', rpy2.situation.RLIB_LINK_MODE.FIXED),
        ('fixed', rpy2.situation.RLIB_LINK_MODE.FIXED),
    ),
)
def test_get_rlib_link_mode(monkeypatch, val, expected):
    if val is None:
        monkeypatch.delenv(
            rpy2.situation.ENVVAR_RLIB_LINK_MODE, raising=False
        )
    else:
        monkeypatch.setenv(rpy2.situation.ENVVAR_RLIB_LINK_MODE, val)
    assert rpy2.situation.get_rlib_link_mode() is expected


def test_get_rlib_link_mode_invalid(monkeypatch):
    monkeypatch.setenv(rpy2.situation.ENVVAR_RLIB_LINK_MODE, 'maybe')
    with pytest.raises(ValueError):
        rpy2.situation.get_rlib_link_mode()


def test_is_glibc_linux_non_glibc(monkeypatch):
    monkeypatch.setattr(platform, 'libc_ver', lambda: ('', ''))
    assert openrlib._is_glibc_linux() is False


def test_register_linux_soname_skipped_off_glibc(monkeypatch):
    monkeypatch.setattr(openrlib, '_is_glibc_linux', lambda: False)
    assert openrlib._register_linux_soname(object(), 'libR.so') is False


@pytest.mark.skipif(
    os.name == 'nt'
    or openrlib.cffi_mode != rpy2.situation.CFFI_MODE.API
    or rpy2.situation.get_rlib_link_mode()
    == rpy2.situation.RLIB_LINK_MODE.FIXED,
    reason='Portable POSIX API-mode binary linkage check',
)
def test_api_extension_no_hardcoded_rlib():
    api_so = getattr(openrlib._rinterface_cffi, '__file__', None)
    assert api_so is not None
    if sys.platform.startswith('linux'):
        readelf = shutil.which('readelf')
        if readelf is None:
            pytest.skip('readelf not available')
        out = subprocess.check_output([readelf, '-d', api_so], text=True)
        for line in out.splitlines():
            if '(NEEDED)' in line:
                assert 'libR' not in line, line
                assert '/' not in line, line
            elif '(RPATH)' in line or '(RUNPATH)' in line:
                assert '/R/lib' not in line, line
                if openrlib.R_HOME:
                    assert openrlib.R_HOME not in line, line
    elif sys.platform == 'darwin':
        otool = shutil.which('otool')
        if otool is None:
            pytest.skip('otool not available')
        deps = subprocess.check_output([otool, '-L', api_so], text=True)
        for line in deps.splitlines()[1:]:
            assert 'libR' not in line, line
            assert 'R.framework' not in line, line
            if openrlib.R_HOME:
                assert openrlib.R_HOME not in line, line
        load_cmds = subprocess.check_output(
            [otool, '-l', api_so], text=True
        ).splitlines()
        for idx, line in enumerate(load_cmds):
            if 'LC_RPATH' in line:
                rpath_block = '\n'.join(load_cmds[idx:idx + 3])
                assert 'R.framework' not in rpath_block, rpath_block
                assert '/R/lib' not in rpath_block, rpath_block
                if openrlib.R_HOME:
                    assert openrlib.R_HOME not in rpath_block, rpath_block


def test_get_symbol_or_fallback():
    func = openrlib._get_symbol_or_fallback('thereisnosuchsymbol',
                                            lambda x: 'fallback')
    assert func(None) == 'fallback'


@pytest.mark.parametrize(
    'rcls,value,func,fallback',
    ((rpy2.rinterface.IntSexpVector, [1, 2, 3],
      openrlib.INTEGER_ELT, openrlib._get_integer_elt_fallback),
     (rpy2.rinterface.BoolSexpVector, [True, True, False],
      openrlib.LOGICAL_ELT, openrlib._get_logical_elt_fallback),
     (rpy2.rinterface.FloatSexpVector, [1.1, 2.2, 3.3],
      openrlib.REAL_ELT, openrlib._get_real_elt_fallback)
    )
)
def test_get_vec_elt_fallback(rcls, value, func, fallback):
    rpy2.rinterface.initr()
    v = rcls(value)
    assert (func(v.__sexp__._cdata, 1)
            ==
            fallback(v.__sexp__._cdata, 1))


@pytest.mark.parametrize(
    'rcls,value,func,getter',
    ((rpy2.rinterface.IntSexpVector, [1, 2, 3],
      openrlib._set_integer_elt_fallback,
      openrlib._get_integer_elt_fallback),
     (rpy2.rinterface.BoolSexpVector, [True, True, False],
      openrlib._set_logical_elt_fallback,
      openrlib._get_logical_elt_fallback),
     (rpy2.rinterface.FloatSexpVector, [1.1, 2.2, 3.3],
      openrlib._set_real_elt_fallback,
      openrlib._get_real_elt_fallback)
    )
)
def test_set_vec_elt_fallback(rcls, value, func, getter):
    rpy2.rinterface.initr()
    v = rcls(value)
    func(v.__sexp__._cdata, 1, value[2])
    assert getter(v.__sexp__._cdata, 1) == value[2]

