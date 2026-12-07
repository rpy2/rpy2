# TODO: make it cffi-buildable with conditional function definition
# (Python if ABI, C if API)
import abc
import enum
import inspect
import logging
from typing import Tuple
import typing
import warnings
from rpy2.rinterface_lib import ffi_proxy
from rpy2.rinterface_lib import openrlib
from rpy2.rinterface_lib import conversion
from rpy2.rinterface_lib import embedded
from rpy2.rinterface_lib import memorymanagement

from _cffi_backend import FFI  # type: ignore


logger = logging.getLogger(__name__)
# Preserve cdata allocated by cffi from garbage collection.
__cffi_protected: typing.Dict[str, typing.Any] = {}
ffi = openrlib.ffi

# TODO: How can I reliably get MAX_INT from limits.h ?
_MAX_INT: int = 2**32-1

_R_PRESERVED = dict()  # type: typing.Dict[int, int]
_PY_PASSENGER: typing.Dict[int, typing.Any] = dict()

FFI_MODE = ffi_proxy.get_ffi_mode(openrlib._rinterface_cffi)


def get_rid(cdata: FFI.CData) -> int:
    """Get the identifier for the R object.

    This is intended to be like Python's `id()`, but
    for R objects mapped by rpy2."""
    return int(ffi.cast('uintptr_t', cdata))


def protected_rids() -> Tuple[Tuple[int, int], ...]:
    """Sequence of R IDs protected from collection by rpy2."""
    keys = tuple(_R_PRESERVED.keys())
    res = []
    for k in keys:
        v = _R_PRESERVED.get(k)
        if v:
            res.append((get_rid(k), v))
    return tuple(res)


def is_cdata_sexp(obj: typing.Any) -> bool:
    """Is the object a cffi `CData` object pointing to an R object ?"""
    if (isinstance(obj, FFI.CData) and
            ffi.typeof(obj).cname == 'struct SEXPREC *'):
        return True
    else:
        return False


def _preserve(cdata: FFI.CData) -> int:
    addr = int(ffi.cast('uintptr_t', cdata))
    count = _R_PRESERVED.get(addr, 0)
    if count == 0:
        openrlib.rlib.R_PreserveObject(cdata)
    _R_PRESERVED[addr] = count + 1
    return addr


def _release(cdata: FFI.CData) -> None:
    addr = int(ffi.cast('uintptr_t', cdata))
    count = _R_PRESERVED[addr] - 1
    if count == 0:
        del _R_PRESERVED[addr]
        openrlib.rlib.R_ReleaseObject(cdata)
    else:
        _R_PRESERVED[addr] = count


@ffi_proxy.callback(ffi_proxy._capsule_finalizer_def,
                    openrlib._rinterface_cffi)
def _capsule_finalizer(cdata: FFI.CData) -> None:
    try:
        openrlib.rlib.R_ClearExternalPtr(cdata)
    except Exception as e:
        warnings.warn('Exception downgraded to warning: %s' % str(e))


# ABI and API modes differs in what is the exact callback object to be
# passed to C code.
if hasattr(openrlib._rinterface_cffi, 'lib'):
    _capsule_finalizer_c = openrlib._rinterface_cffi.lib._capsule_finalizer
else:
    _capsule_finalizer_c = None


class CapsuleBase:

    _cdata: FFI.CData

    @property
    def typeof(self) -> int:
        return _TYPEOF(self._cdata)

    @property
    def rid(self) -> int:
        return get_rid(self._cdata)


class UninitializedRCapsule(CapsuleBase):

    @property
    def _cdata(self):
        raise RuntimeError('The embedded R is not initialized.')

    @property
    def typeof(self) -> int:
        return self._typeof

    def __init__(self, typeof):
        self._typeof = typeof


class UnmanagedSexpCapsule(CapsuleBase):

    __slots__ = ('_cdata', )

    def __init__(self, cdata: FFI.CData):
        assert is_cdata_sexp(cdata)
        self._cdata = cdata


class SexpCapsule(CapsuleBase):

    __slots__ = ('_cdata', )

    def __init__(self, cdata: FFI.CData):
        assert is_cdata_sexp(cdata)
        _preserve(cdata)
        self._cdata = cdata

    def __del__(self):
        try:
            _release(self._cdata)
        except Exception as e:
            # _release can be None while capsules when Python is terminating
            # and R is being shutdown, resulting in a race condition when
            # freeing python objects.
            if _release is None:
                pass
            else:
                raise e


class SexpCapsuleWithPassenger(SexpCapsule):
    __slots__ = ('_cdata', '_passenger')

    def __init__(self, cdata: FFI.CData, passenger, ptr):
        assert is_cdata_sexp(cdata)
        addr = _preserve(cdata)
        _PY_PASSENGER[addr] = passenger
        self._cdata = cdata
        self._passenger = ptr

    def __del__(self):
        addr = get_rid(self._cdata)
        _release(self._cdata)
        if addr not in _PY_PASSENGER:
            del _PY_PASSENGER[addr]


class SupportsSEXP(object, metaclass=abc.ABCMeta):

    @abc.abstractproperty
    def __sexp__(self):
        pass


# TODO: deprecate.
def _findvar(symbol, r_environment):
    raise RuntimeError(
        """This function is deprectated. Use "_getvar" instead.
        Mind that the order of arguments changed.
        """)


def _findfun(symbol, r_environment):
    rlib = openrlib.rlib
    return rlib.Rf_findFun(symbol,
                           r_environment)


@ffi_proxy.callback(ffi_proxy._exec_getvar_def,
                    openrlib._rinterface_cffi)
def _exec_getvar(cdata):
    cdata_struct = openrlib.ffi.cast('struct RPY2_sym_env_data *', cdata)
    res = openrlib.rlib.R_getVar(
        cdata_struct.symbol,
        cdata_struct.environment,
        cdata_struct.inherits
    )
    cdata_struct.data = res
    return


def findvar_in_frame(rho, symbol):
    raise RuntimeError(
        """This function is deprectated. Use "getvar" instead.
        Mind that the order of arguments changed.
        """)


def _getvar(symbol, rho, inherits):
    """Safer wrapper around Rf_getVar()

    Run the function R_getVar() in R's C-API through
    R_ToplevelExec().

    Note: All arguments, and the object returned, are C-level
    R objects.

    Args:
    - symbol: An R symbol (as returned by Rf_install())
    - rho: An R environment.
    - inherits: A Rboolean
    Returns:
    The object found.
    """
    # One would expect this to be like
    #   res = _rinterface._findfun(symbol, self.__sexp__._cdata)
    # but R's findfun will segfault if an error occurs while
    # accessing the matching object in the environment.
    exec_data = ffi.new(
        'struct RPY2_sym_env_data *',
        [symbol, rho, inherits, openrlib.rlib.R_NilValue]
    )
    _ = openrlib.rlib.R_ToplevelExec(
        openrlib.rlib._exec_getvar,
        exec_data
    )
    if _ != openrlib.rlib.TRUE:
        raise embedded.RRuntimeError(
            'R C-API Rf_getVar()'
        )
    return exec_data.data


def getvar(symbol, rho, inherits):
    """Safer wrapper around R_getVar()

    Note: All arguments, and the object returned, are C-level
    R objects.

    Args:
    - symbol: An R symbol (as returned by Rf_install())
    - rho: An R environment.
    - inherits: A Rboolean
    Returns:
    The object found.
    """
    res = None
    emptyenv_rid = get_rid(openrlib.rlib.R_EmptyEnv)
    with memorymanagement.rmemory() as rmemory:
        while get_rid(rho) != emptyenv_rid:
            if (
                    openrlib.rlib.R_existsVarInFrame(
                        rho,
                        symbol
                    ) == openrlib.rlib.TRUE
            ):
                res = rmemory.protect(
                    _getvar_wrap(
                        symbol, rho,
                        inherits
                    )
                )
                break
            if inherits == openrlib.rlib.FALSE:
                break
            rho = rmemory.protect(openrlib.rlib.R_ParentEnv(rho))
        if res is None:
            raise KeyError("R symbol '%s' not found" % symbol)
        else:
            return res


if FFI_MODE is ffi_proxy.InterfaceType.ABI:
    _getvar_wrap = openrlib.rlib.R_getVar
elif FFI_MODE is ffi_proxy.InterfaceType.API:
    _getvar_wrap = _getvar
else:
    raise ImportError('cffi mode unknown: %s' % FFI_MODE)


def _GET_DIM(robj):
    res = openrlib.rlib.Rf_getAttrib(robj,
                                     openrlib.rlib.R_DimSymbol)
    return res


def _GET_DIMNAMES(robj) -> FFI.CData:
    res = openrlib.rlib.Rf_getAttrib(robj,
                                     openrlib.rlib.R_DimNames)
    return res


def _GET_LEVELS(robj: FFI.CData) -> FFI.CData:
    res = openrlib.rlib.Rf_getAttrib(robj,
                                     openrlib.rlib.R_LevelsSymbol)
    return res


def _GET_NAMES(robj: FFI.CData) -> FFI.CData:
    res = openrlib.rlib.Rf_getAttrib(robj,
                                     openrlib.rlib.R_NamesSymbol)
    return res


def _TYPEOF(robj: FFI.CData) -> int:
    return robj.sxpinfo.type


def _NAMED(robj: FFI.CData) -> int:
    return robj.sxpinfo.named


def _MAYBE_REFERENCED(robj: FFI.CData) -> int:
    return not openrlib.rlib.NO_REFERENCES(robj)


def _NOT_SHARED(robj: FFI.CData) -> int:
    return not openrlib.rlib.MAYBE_SHARED(robj)


def _string_getitem(cdata: FFI.CData, i: int) -> str | None:
    with openrlib.lock:
        elt = openrlib.rlib.STRING_ELT(cdata, i)
        if elt == openrlib.rlib.R_NaString:
            res = None
        else:
            res = conversion._rchar_to_str(
                elt,
                conversion._ENC_PY
            )
    return res


# TODO: still used ?
def _string_setitem(cdata: FFI.CData, i: int, CE: int, value_b) -> None:
    rlib = openrlib.rlib
    rlib.SET_STRING_ELT(
        cdata, i, rlib.Rf_mkCharCE(value_b, CE)
    )


def _has_slot(cdata: FFI.CData, name_b) -> bool:
    res = openrlib.rlib.R_has_slot(cdata, name_b)
    return bool(res)


def build_rcall(rfunction,
                args=[],
                kwargs=[]):
    rlib = openrlib.rlib
    with memorymanagement.rmemory() as rmemory:
        rcall = rmemory.protect(
            rlib.Rf_allocLang(len(args)+len(kwargs)+1)
        )
        rlib.SETCAR(rcall, rfunction)
        item = rmemory.protect(rlib.CDR(rcall))
        for val in args:
            cdata = rmemory.protect(conversion._get_cdata(val))
            rlib.SETCAR(item, cdata)
            item = rmemory.protect(rlib.CDR(item))
        for key, val in kwargs:
            if key is not None:
                _assert_valid_slotname(key)
                rlib.SET_TAG(
                    item,
                    rlib.Rf_installChar(
                        conversion._str_to_charsxp(key)
                    )
                )
            cdata = rmemory.protect(conversion._get_cdata(val))
            rlib.SETCAR(item, cdata)
            item = rmemory.protect(rlib.CDR(item))
    return rcall


def _evaluated_promise(function):
    def _(*args, **kwargs):
        robj = function(*args, **kwargs)
        if _TYPEOF(robj) == openrlib.rlib.PROMSXP:
            robj = openrlib.rlib.Rf_eval(
                robj,
                openrlib.rlib.R_GlobalEnv)
        return robj
    return _


def _python_index_to_c(cdata: FFI.CData, i: int) -> int:
    """Compute the C value for a Python-style index.

    The function will translate a Python-style index that
    can be either positive or negative, if the later to
    indicate that indexing is relative to the end of the
    sequence, into a strictly positive or null index as
    use in C.

    Raises an exception IndexError if out of bounds."""

    with openrlib.lock:
        size = openrlib.rlib.Rf_xlength(cdata)
    if i < 0:
        # x = [0,1,2,3]
        # x[-3] = x[size + (-3)] = x[4 - 3] = x[1] = 1
        # x[-2] = x[size + (-2)] = x[4 - 2] = x[2] = 2
        i = size + i
    if i >= size or i < 0:
        raise IndexError('index out of range')
    return i


# TODO: make it a general check for names or symbols ?
def _assert_valid_slotname(name: str) -> None:
    if not isinstance(name, str):
        raise ValueError('Invalid name %s' % repr(name))
    elif len(name) == 0:
        raise ValueError('The name cannot be an empty string')


@openrlib.rlocked
def _list_attrs(cdata: FFI.CData) -> FFI.CData:
    rlib = openrlib.rlib
    attrs = rlib.ATTRIB(cdata)
    nvalues = rlib.Rf_length(attrs)
    if rlib.Rf_isList(cdata):
        namesattr = rlib.Rf_getAttrib(cdata, rlib.R_NamesSymbol)
        if namesattr != rlib.R_NilValue:
            nvalues += 1
    else:
        namesattr = rlib.R_NilValue

    with memorymanagement.rmemory() as rmemory:
        names = rmemory.protect(
            rlib.Rf_allocVector(rlib.STRSXP, nvalues))
        attr_i = 0
        if namesattr != rlib.R_NilValue:
            rlib.SET_STRING_ELT(names, attr_i,
                                rlib.PRINTNAME(rlib.R_NamesSymbol))
            attr_i += 1

        while attrs != rlib.R_NilValue:
            tag = rlib.TAG(attrs)
            if _TYPEOF(tag) == rlib.SYMSXP:
                rlib.SET_STRING_ELT(names, attr_i,
                                    rlib.PRINTNAME(tag))
            else:
                rlib.SET_STRING_ELT(
                    names,
                    attr_i,
                    rlib.R_BlankString
                )
            attrs = rlib.CDR(attrs)
            attr_i += 1
    return names


@openrlib.rlocked
def _remove(name: FFI.CData, env: FFI.CData, inherits) -> FFI.CData:
    rlib = openrlib.rlib
    with memorymanagement.rmemory() as rmemory:
        internal = rmemory.protect(
            conversion._str_to_symsxp('.Internal', conversion._ENC_PY)
        )
        remove = rmemory.protect(
            conversion._str_to_symsxp('remove', conversion._ENC_PY)
        )
        args = rmemory.protect(rlib.Rf_lang4(remove, name,
                                             env, inherits))
        call = rmemory.protect(rlib.Rf_lang2(internal, args))
        # TODO: use tryEval instead and catch errors.
        res = rlib.Rf_eval(call, rlib.R_GlobalEnv)
    return res


@openrlib.rlocked
def _geterrmessage() -> str | None:
    rlib = openrlib.rlib
    # TODO: use isString and installTrChar
    with memorymanagement.rmemory() as rmemory:
        symbol = rmemory.protect(
            conversion._str_to_symsxp('geterrmessage', conversion._ENC_PY)
        )
        geterrmessage = rmemory.protect(
            getvar(
                symbol,
                rlib.R_GlobalEnv,
                rlib.TRUE
            )
        )
        call_r = rmemory.protect(
            rlib.Rf_lang1(geterrmessage)
        )
        res = rmemory.protect(
            rlib.Rf_eval(call_r, rlib.R_GlobalEnv)
        )
        res = _string_getitem(res, 0)
    return res


@openrlib.rlocked
def serialize(cdata: FFI.CData, cdata_env: FFI.CData) -> FFI.CData:
    """Serialize an R object to an R string.

    Note that the R string returned is *not* protected from
    the R garbage collection."""

    rlib = openrlib.rlib

    with memorymanagement.rmemory() as rmemory:
        sym_serialize = rmemory.protect(
            conversion._str_to_symsxp('serialize', conversion._ENC_PY)
        )
        func_serialize = rmemory.protect(
            _findfun(sym_serialize, rlib.R_BaseEnv))
        r_call = rmemory.protect(
            rlib.Rf_lang3(func_serialize, cdata, rlib.R_NilValue)
        )
        error_occured = ffi.new('int *', 0)
        res = rlib.R_tryEval(r_call,
                             cdata_env,
                             error_occured)
        if error_occured[0]:
            raise embedded.RRuntimeError(_geterrmessage())
        return res


@openrlib.rlocked
def unserialize(cdata: FFI.CData, cdata_env: FFI.CData) -> FFI.CData:
    """Unserialize an R string to an R object.

    Note that the R object returned is *not* protected from
    the R garbage collection."""

    rlib = openrlib.rlib

    with memorymanagement.rmemory() as rmemory:
        sym_unserialize = rmemory.protect(
            conversion._str_to_symsxp('unserialize', conversion._ENC_PY)
        )
        func_unserialize = rmemory.protect(_findfun(sym_unserialize,
                                                    rlib.R_BaseEnv))
        r_call = rmemory.protect(
            rlib.Rf_lang2(func_unserialize, cdata)
        )
        error_occured = ffi.new('int *', 0)
        res = rlib.R_tryEval(r_call,
                             cdata_env,
                             error_occured)
        if error_occured[0]:
            raise embedded.RRuntimeError(_geterrmessage())

        return res


@ffi_proxy.callback(ffi_proxy._evaluate_in_r_def,
                    openrlib._rinterface_cffi)
def _evaluate_in_r(rargs: FFI.CData) -> FFI.CData:
    # An uncaught exception in the boby of this function would
    # result in a segfault. we wrap it in a try-except an report
    # exceptions as logs.

    rlib = openrlib.rlib
    try:
        rargs = rlib.CDR(rargs)
        cdata = rlib.CAR(rargs)
        if (_TYPEOF(cdata) != rlib.EXTPTRSXP):
            # TODO: also check tag
            #    (rlib.R_ExternalPtrTag(sexp) == '.Python')
            logger.error('The fist item is not an R external pointer.')
            return rlib.R_NilValue
        handle = rlib.R_ExternalPtrAddr(cdata)
        func = ffi.from_handle(handle)
        pyargs = []
        pykwargs = {}
        # R and Python function definitions differ. In R all arguments
        # are optionally named, that is like "positional or keyword" arguments
        # in Python. "positional or keyword" happens to be default for
        # arguments without a default *unless* the ellipsis `*args` is used,
        # in which case all arguments prior to it become positional-only.
        # We will want to skip naming positional-only arguments although R
        # might.
        # TODO: Extraction information by inspecting the signature of the
        # Python function will be done for each call. This is a performance burden.
        # Is there a way to do it at "rternalization" time and access the result at
        # call time?
        # TODO: An other optimization would be to have a streamlined path for
        # function that only have POSITIONAL_ONLY parameters (or may be
        # POSITIONAL_ONLY and/or KEYWORD_ONLY).
        pyfunc_params_iter = inspect.signature(func).parameters.items()
        py_posonly = []
        py_has_ellipsis = False
        py_positionalorkw = []
        for paramname, paramval in pyfunc_params_iter:
            if paramval.kind is inspect.Parameter.POSITIONAL_ONLY:
                py_posonly.append(paramname)
            elif (paramval.kind is inspect.Parameter.VAR_POSITIONAL
                  or
                  paramval.kind is inspect.Parameter.VAR_KEYWORD):
                py_has_ellipsis = True
            elif paramval.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD:
                py_positionalorkw.append(paramname)
            else:
                # KEYWORD_ONLY from now on.
                break
        rarg_i = -1
        rargs = rlib.CDR(rargs)
        while rargs != rlib.R_NilValue:
            rarg_i += 1
            cdata = rlib.CAR(rargs)
            if rlib.Rf_isNull(rlib.TAG(rargs)):
                # Unnamed argument
                pyargs.append(conversion._cdata_to_rinterface(cdata))
            else:
                # Named arguments
                rname = rlib.PRINTNAME(rlib.TAG(rargs))
                name = conversion._rchar_to_str(
                    rname,
                    conversion._ENC_PY
                )
                if rarg_i < len(py_posonly):
                    if py_posonly[rarg_i] == name:
                        # This is an unnamed argument and names are matching.
                        pyargs.append(conversion._cdata_to_rinterface(cdata))
                    else:
                        # The R call is considering the parameter as a named one
                        # and the position is not conserved. This is can lead
                        # to unnoticed issues, and difficult to debug ones when
                        # they are. It is better to report the issue here.
                        raise RuntimeError(
                            'Parameter name mismatch. R call considering the argument '
                            f'"{py_posonly[rarg_i]}" as a position-independent '
                            'keyword argument while it is positional-only '
                            'in the rternalized Python function.'
                        )
                elif (
                        py_has_ellipsis
                        and
                        (rarg_i < (len(py_posonly) + len(py_positionalorkw)))
                ):
                    if py_positionalorkw[rarg_i - len(py_posonly)] == name:
                        # This is considered an unnamed argument and names are matching.
                        pyargs.append(conversion._cdata_to_rinterface(cdata))
                    else:
                        # The R call is considering the parameter as a named one
                        # and the position is not conserved. This is can lead
                        # to unnoticed issues, and difficult to debug ones when
                        # they are. It is better to report the issue here.
                        raise RuntimeError(
                            'Parameter name mismatch. R call considering the argument '
                            f'"{py_posonly[rarg_i]}" as a position-independent '
                            'keyword argument while it is positional-or-keyword '
                            'followed by an positional ellipsis `*args` in the '
                            'rternalized Python function.'
                        )
                else:
                    pykwargs[name] = conversion._cdata_to_rinterface(cdata)
            rargs = rlib.CDR(rargs)

        res = func(*pyargs, **pykwargs)
        # The object is whatever the "rternalized" function `func`
        # is returning and we need to cast that result into a SEXP
        # that R's C API can handle. At the same time we need to ensure
        # that the R is:
        # - protected from garbage collection long enough to let the R
        #   code that called the rternalized function complete.
        # - eventually its memory is freed to prevent a leak.
        # To that end, we create a SEXP object to be returned that is
        # not managed by rpy2, leaving the object's lifespan under R's
        # sole control.
        if (
                hasattr(res, '_sexpobject') and
                isinstance(res._sexpobject, SexpCapsule)
        ):
            return res._sexpobject._cdata
        else:
            return conversion._python_to_cdata(res)
    except Exception as e:
        logger.error('%s: rternalized %s' % (type(e).__name__, e))
        return rlib.R_NilValue


@openrlib.rlocked
def _register_external_symbols() -> None:
    python_cchar = ffi.new('char []', b'.Python')
    ffi_proxy = openrlib.ffi_proxy
    if (
            ffi_proxy.get_ffi_mode(openrlib._rinterface_cffi)
            ==
            ffi_proxy.InterfaceType.ABI
    ):
        python_callback = ffi.cast('DL_FUNC', _evaluate_in_r)
    else:
        python_callback = ffi.cast('DL_FUNC', openrlib.rlib._evaluate_in_r)
    externalmethods = ffi.new(
        'R_ExternalMethodDef[]',
        [[python_cchar,
          python_callback,
          -1],
         [ffi.NULL, ffi.NULL, 0]])
    openrlib.rlib.R_registerRoutines(
        openrlib.rlib.R_getEmbeddingDllInfo(),
        ffi.NULL,
        ffi.NULL,
        ffi.NULL,
        externalmethods
    )
    # Protect elements from garbage collection.
    __cffi_protected['python_R_ExternalMethodDef'] = (python_cchar,
                                                      python_callback,
                                                      externalmethods)


class PARSING_STATUS(enum.Enum):
    PARSE_NULL = openrlib.rlib.PARSE_NULL
    PARSE_OK = openrlib.rlib.PARSE_OK
    PARSE_INCOMPLETE = openrlib.rlib.PARSE_INCOMPLETE
    PARSE_ERROR = openrlib.rlib.PARSE_ERROR
    PARSE_EOF = openrlib.rlib.PARSE_EOF


class RParsingError(Exception):

    def __init__(self, msg: str,
                 status: PARSING_STATUS | None = None):
        full_msg = (
            '{msg} - {status}'
            .format(msg=msg, status=status)
        )
        super().__init__(full_msg)
        self.status = status


@ffi_proxy.callback(ffi_proxy._parsevector_wrap_def,
                    openrlib._rinterface_cffi)
@openrlib.rlocked
def _parsevector_wrap(data: FFI.CData):
    try:
        cdata, num, status = ffi.from_handle(data)
        res = openrlib.rlib.R_ParseVector(
            cdata,  # text
            num,
            status,
            openrlib.rlib.R_NilValue)
    except Exception as e:
        res = openrlib.rlib.R_NilValue
        logger.error('_parsevector_wrap: %s', str(e))
    return res


# TODO: is this complete ?
@ffi_proxy.callback(ffi_proxy._handler_def,
                    openrlib._rinterface_cffi)
def _handler_wrap(cond, hdata: FFI.CData):
    return ffi.NULL  # openrlib.rlib.R_NilValue


if FFI_MODE is ffi_proxy.InterfaceType.ABI:
    _parsevector_wrap = _parsevector_wrap
    _handler_wrap = _handler_wrap
elif FFI_MODE is ffi_proxy.InterfaceType.API:
    _parsevector_wrap = openrlib.rlib._parsevector_wrap
    _handler_wrap = openrlib.rlib._handler_wrap
else:
    raise ImportError('cffi mode unknown: %s' % FFI_MODE)


def _parse(cdata: FFI.CData, num, rmemory) -> FFI.CData:
    status = ffi.new('ParseStatus *')
    data = ffi.new_handle((cdata, num, status))
    hdata = ffi.NULL
    with openrlib.rlock:
        res = rmemory.protect(
            openrlib.rlib.R_tryCatchError(
                _parsevector_wrap, data,
                _handler_wrap, hdata
            )
        )
        # TODO: design better handling of possible status:
        # PARSE_NULL,
        # PARSE_OK,
        # PARSE_INCOMPLETE,
        # PARSE_ERROR,
        # PARSE_EOF
        if status[0] != openrlib.rlib.PARSE_OK:
            raise RParsingError('Parsing status not OK',
                                status=PARSING_STATUS(status[0]))
        return res
