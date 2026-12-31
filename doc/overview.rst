

********
Overview
********


Background
==========

`Python`_ is a popular
all-purpose scripting language, while `R`_ (an open source implementation
of the S/Splus language)
is a scripting language mostly popular for data analysis, statistics, and
graphics. If you are reading this, there are good chances that you are
at least familiar with one or both.

.. _Python: http://www.python.org
.. _R: http://www.r-project.org

Having an interface between both languages to benefit from the
libraries of one language while working in the other appeared
desirable; an early option to achieve it was the RSPython project,
itself part of the `Omegahat project`_.

A bit later, the RPy project appeared and focused on providing simple and
robust access to R from within Python, with the initial Unix-only releases
quickly followed by Microsoft and MacOS compatible versions.
This project is referred to as RPy-1.x in the
rest of this document.

.. _Omegahat project: http://www.omegahat.org/RSPython

The present documentation describes RPy2, an evolution of RPy-1.x.
Naturally RPy2 is inspired by RPy, but also by Alexander Belopolsky's contributions
that were waiting to be included into RPy.

This effort can be seen as a redesign and rewrite of the RPy package, and this
unfortunately means there is not enough left in common to ensure compatibility.


.. _install-installation:

Installation
============

	   
Requirements
------------

Currently the development is done on UNIX-like operating systems with the
following software versions. Those are the recommended
versions to run rpy2 with.

======== =====================================================================
Software Versions
======== =====================================================================
 Python   >=3.10
 R        >=4.5 
======== =====================================================================

Running Rpy2 will require compiled libraries for R, Python, and readline;
building rpy2 will require the corresponding development headers 
(check the documentation for more information about builing rpy2). 

Alternative Python implementations
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

CPython is the target implementation, and because of presence of C code
in rpy2 is it currently not possible to run the package on Jython.
For that same reason, running it with Pypy is expected to require
some effort.

Upgrading from an older release of rpy2
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

In order to upgrade one will have to first remove older
installed rpy2 packages then and only then install
a version of rpy2.

To do so, or to check whether you have an earlier version
of rpy2 installed, do the following in a Python console:

.. code-block:: python

   import rpy2
   rpy2.__path__

An error during execution means that you do not have any older
version of rpy2 installed and you should proceed to the next section.

If this returns a string containing a path, you should go to that path
and remove all files and directories starting with *rpy2*. To make sure
that the cleaning is complete, open a new Python session and check that
the above code results in an error.


Download
--------

The following options are available for download:

  * Source packages. Released versions are available on Pypi
    (Sourceforge is no longer used).
    Snapshots of the development version can be downloaded from
    github

    .. note::
       The repository on bitbucket has several release branches
       starting with `v`.

  * Pre-compiled binary packages for

    * Apple's MacOS X are now also available on pypi

    * Linux distributions are sometimes available. Check with your distribution


Linux precompiled binaries
--------------------------

Linux distribution have packaging systems, and rpy2 is present
in a number of them, either as a pre-compiled package or a source
package compiled on-the-fly.

.. note:: 

   Those versions will often be older than the latest rpy2 release.

Known distributions are: Debian and related (such as Ubuntu - often
the most recent thanks to Dirk Eddelbuettel), Suse, RedHat, Mandrake,
Gentoo.

OS X (MacOS) precompiled binaries
---------------------------------

rpy2 is in Macports, Homebrew, and Fink. Binary are now also availabe on pypi.


.. index::
  single: install;source

Install from source
-------------------

.. _install-easyinstall:

easy_install and pip
^^^^^^^^^^^^^^^^^^^^

The source package is on the PYthon Package Index (PYPI), and the
*pip* or *easy_install* scripts can be used whenever available.
The shell command will then just be:

.. code-block:: bash

   # minimal
   pip install rpy2

   # or
   # to run tests
   pip install rpy2[test]

   # or
   # all dependencies
   pip install rpy2[all]


Upgrading an existing installation is done with:

.. code-block:: bash

	 # recommended:
   pip install rpy2 --upgrade


Both utilities have a list of options and their respective documentation should
be checked for details.

.. note::

   Starting with rpy2 3.2.0, rpy2 can built and used with :mod:`cffi`'s ABI or
   API modes (releases 3.0.x and 3.1.x were using the ABI mode exclusively).
   At the time of writing the default is still the ABI mode but the choice
   can be controlled through the environment variable
   `RPY2_CFFI_MODE`. If set, possible values are `ABI` (default if the environment
   variable is not set), `API`, or `BOTH`. When the latter, both `API` and `ABI`
   modes are built, and the choice of which one to use can be made at run time.

.. _install-setup:

source archive
^^^^^^^^^^^^^^

To install from a downloaded source archive `<rpy_package>`, do in a shell:

.. code-block:: bash

  tar -xzf <rpy_package>.tar.gz
  cd <rpy_package>

  
  python setup.py build install
  # or
  pip install .
  # or (to install requirements to test
  pip install .[test]

  

This will build the package, guessing the R HOME from
the R executable found in the `PATH`.


Compiling on Linux
^^^^^^^^^^^^^^^^^^

Given that you have the libraries and development headers listed above, this
should be butter smooth.

The most frequent errors seem to be because of missing headers.


Compiling on OS X
^^^^^^^^^^^^^^^^^

*XCode* tools will be required in order to build rpy2 in API mode. Please refer to the documentation on the Apple
site for more details about what they are and how to install them.


Linking against R's shared library
----------------------------------

Starting with rpy2 3.7.0, POSIX (Linux, macOS, FreeBSD) builds of the CFFI API
extension no longer link directly against ``libR`` or embed a build-time
``rpath`` by default. Instead, R symbols are left unresolved at link time and
:mod:`rpy2.rinterface_lib.openrlib` locates ``libR`` at runtime from ``R_HOME``
(or ``R RHOME``) and loads it with ``RTLD_GLOBAL`` before importing
``_rinterface_cffi_api`` (or reuses an already-loaded ``libR`` when Python is
embedded inside R). This prevents pre-compiled wheels from recording an
absolute build-machine library path (such as a versioned macOS ``R.framework``
install name or a build-specific Linux ``DT_RUNPATH``) and makes binaries
portable across R releases and installation layouts (CRAN installers, Homebrew,
Conda, ``rig``, system packages, or custom ``R_HOME``).

On Windows, the extension continues to link against ``R.dll`` by relative name
and adds R's ``bin`` directory at runtime via ``os.add_dll_directory``.

The build-time and runtime linking behavior can be controlled with the
following environment variables:

``RPY2_RLIB_LINK_MODE`` (build time)
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Controls how the CFFI API extension links against ``libR`` on POSIX systems
when building from source (case-insensitive):

- ``DYNAMIC`` *(default when unset or empty)*: Do not link directly against
  ``libR`` or embed ``-Wl,-rpath``; resolve and preload ``libR`` dynamically at
  runtime.
- ``FIXED``: Restore the legacy build behavior, linking directly against
  ``libR`` (and ``BLAS_LIBS``) and embedding ``-Wl,-rpath`` pointing to the
  build-time R library directory. This can be useful when building from source
  for a single fixed R installation.

Any other non-empty value raises a :exc:`ValueError`.

.. code-block:: bash

   # Build from source with a fixed rpath / direct link to libR:
   RPY2_RLIB_LINK_MODE=FIXED pip install --no-binary rpy2-rinterface rpy2

``RPY2_LINUX_SONAME_FALLBACK`` (runtime, Linux/glibc only)
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

On Linux, upstream R commonly builds ``libR.so`` (as well as ``libRblas.so``
and ``libRlapack.so``) without a ``DT_SONAME`` ELF entry, while R's compiled
packages (such as ``stats.so`` or ``methods.so``) declare ``DT_NEEDED:
libR.so`` without an ``rpath``. When using a non-system R installation (for
example ``rig`` or ``/opt/R/<version>``) without ``LD_LIBRARY_PATH`` set prior
to starting Python, glibc cannot match ``libR.so`` to the already-loaded full
path.

When this occurs on Linux with GNU libc (``glibc``), :mod:`rpy2.rinterface_lib.openrlib`
attempts a fallback that registers bare SONAMEs (``libR.so``, and
``libRblas.so`` / ``libRlapack.so`` when present) on glibc's ``link_map`` via
``dlinfo(RTLD_DI_LINKMAP)``, and emits a :exc:`RuntimeWarning`. Because
mutating ``link_map->l_name`` causes tools that read it (such as ``dladdr()``,
``gdb``, or profilers) to see the bare SONAME instead of the full path, setting
``LD_LIBRARY_PATH`` before starting Python is recommended when using non-system
R installations:

.. code-block:: bash

   export LD_LIBRARY_PATH="$(python -m rpy2.situation LD_LIBRARY_PATH):${LD_LIBRARY_PATH}"

The fallback is never attempted on macOS, FreeBSD, Windows, or non-glibc Linux
(such as ``musl``), and is skipped automatically when ``LD_LIBRARY_PATH``
already includes R's library directory or when ``libR.so`` is already
resolvable (e.g. system ``/usr/lib/libR.so`` or Conda R).

Accepted values for ``RPY2_LINUX_SONAME_FALLBACK`` (case-insensitive):

- ``1`` or ``true`` *(default when unset or empty)*: Enable the glibc SONAME
  fallback (with a :exc:`RuntimeWarning` when triggered).
- ``0`` or ``false``: Disable the fallback. When disabled and ``LD_LIBRARY_PATH``
  is not configured for a non-system R installation whose ``libR.so`` cannot be
  loaded directly, loading API mode fails instead of modifying ``link_map``.

Any other non-empty value (including strings such as ``on``, ``off``, ``yes``,
or ``no``) raises a :exc:`ValueError`.

.. index::
  single: test;whole installation

Test an installation
--------------------

An installation can be tested for functionalities, and whenever necessary 
the different layers constituting the packages can be tested independently.

.. code-block:: bash

   pytest --pyargs 'rpy2.tests'

The documentation for `pytest` should be consulted to customize how
tests are run.

Contents
========

The package is made of several sub-packages or modules:

:mod:`rpy2.rinterface`
----------------------

Low-level interface to R, when speed and flexibility
matter most. Close to R's C-level API.

:mod:`rpy2.robjects`
--------------------

High-level interface, when ease-of-use matters most.
Should be the right pick for casual and general use.
Based on the previous one.

:mod:`rpy2.interactive`
-----------------------

High-level interface, with an eye for interactive work. Largely based
on :mod:`rpy2.robjects`.

:mod:`rpy2.rlike`
-----------------

Data structures and functions to mimic some of R's features and specificities
in pure Python (no embedded R process).



Design notes
============


When designing rpy2, attention was given to:

- render the use of the module simple from both a Python or R user's perspective,

- minimize the need for knowledge about R, and the need for tricks and workarounds,

- allow to customize a lot while remaining at the Python level (without having to go down to C-level).


:mod:`rpy2.robjects` implements an extension to the interface in
:mod:`rpy2.rinterface` by extending the classes for R
objects defined there with child classes.

The choice of inheritance was made to facilitate the implementation
of mostly inter-exchangeable classes between :mod:`rpy2.rinterface`
and :mod:`rpy2.robjects`. For example, an :class:`rpy2.rinterface.SexpClosure`
can be given any :class:`rpy2.robjects.RObject` as a parameter while
any :class:`rpy2.robjects.Function` can be given any
:class:`rpy2.rinterface.Sexp`. Because of R's functional basis,
a container-like extension is also present.

However, inheritance is not the only choice. Any custome class implementing
the interface :class:`rpy2.rinterface.SupportsSEXP` can integrate seamlessly
and be used with the rest of rpy2.


Acknowledgements
================

Acknowledgements for contributions, support, and early testing go to (alphabetical order):

Philipp A.,
Alexander Belopolsky,
Dan Brown,
Beau Bruce,
Brad Buran,
Erik Cederstrand,
Brad Chapman,
Evgeny Cherkashin,
Dav Clark,
Peter Cock,
Michaël Defferrard,
Dirk Eddelbuettel,
Isuru Fernando,
Daniel Ge,
Christoph Gohlke,
Dale Jung,
Thomas Kluyver,
David Koppstein,
Michał Krassowski,
Antony Lee,
Kenneth Lyons,
Mikolaj Magnuski,
Gijs Molenaar,
Walter Moreira, 
Laurent Oget,
Pablo Oliveira,
John Owens,
Fabian Philips,
Andrey Portnoy,
Nicolas Rapin,
Brad Reisfeld,
Joon Ro,
Andy Shapiro,
Justin Shenk,
Grzegorz Slodkowicz,
Joan Smith,
Nathaniel J. Smith,
Jeff Tratner,
Gregory Warnes,
Liang-Bo Wang,
as well as
the JRI author(s),
the R authors,
R-help list responders,
Numpy list responders,
and other contributors.
