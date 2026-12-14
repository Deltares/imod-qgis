Useful links 
============

The PyQt5 and PyQgis documentation is quite scattered, and often we have to
resort to reading the C++ API or calling ``dir()``. Here is a list of useful
links which provide some information or examples on how to do things. Below are
some useful links that helped us develop the plugin and its' test bench.

PyQgis
------

* [PyQgis API](https://qgis.org/pyqgis/3.16/)
* [QGIS 3 Cheatsheet](https://github.com/All4Gis/QGIS-cheat-sheet/blob/master/QGIS3.md)

Testing PyQgis
--------------

* [QGIS plugin testing demo](https://github.com/opengisch/qgis_plugins_test_demo)
* [Python tests in QGIS repository](https://github.com/qgis/QGIS/tree/master/tests/src/python)
* [GUI testing PyQt5 with signalspy](https://sharplydescribed.wordpress.com/2020/09/17/gui-qt5-testing-with-python-qsignalspy-qtest/)
* [QTest in QGIS](https://gis.stackexchange.com/questions/250234/qtest-interactions-with-the-qgis-map-canvas)

Running the tests
=================

The plugin supports QGIS 3 (Qt5) and QGIS 4 (Qt6). Use the ``qgis.PyQt``
imports and fully scoped enums (e.g. ``Qt.AlignmentFlag.AlignLeft``) so the
code runs on both.

For fast local tests, [pixi](https://pixi.sh) runs pytest against conda-forge
QGIS. The tests use pytest-qgis to create the QGIS application and a mocked
QGIS interface:

```
pixi run test               # QGIS 4
pixi run -e qgis3 test      # QGIS 3
```

CI also runs the complete pytest suite inside the official QGIS images. This
starts the actual QGIS application with the plugin enabled and tests against
its real interface. On a system with Docker and bash, run the same jobs with:

```
pixi run test-docker-qgis3
pixi run test-docker-qgis4
```

On Windows, with Docker running Linux containers, run these commands from PowerShell
in the repository root:

```powershell
docker run --rm --platform linux/amd64 --volume "${PWD}:/tests_directory" docker.io/qgis/qgis:3.44 bash /tests_directory/scripts/docker_run_tests.sh
docker run --rm --platform linux/amd64 --volume "${PWD}:/tests_directory" docker.io/qgis/qgis:4.2 bash /tests_directory/scripts/docker_run_tests.sh
```

The first run downloads the image. Both container runs install the required
system dependency, set up the plugin in a QGIS profile, and run QGIS under
Xvfb. A nonzero pytest status, QGIS failure, missing result, or timeout fails
the container run.

Packaging
=========

``pixi run package`` creates ``imodqgis.zip`` from the current ``imodqgis``
folder, which can be installed in QGIS via *Plugins > Manage and Install
Plugins > Install from ZIP*.

Updating vendored pyqtgraph
===========================

pyqtgraph is bundled in ``imodqgis/dependencies/pyqtgraph_<version>``, because
installing dependencies in QGIS is unreliable. The plugins.qgis.org security
scan *blocks* plugin versions containing ``eval``, ``exec``, ``pickle`` or
``shell=True`` (bandit rules B102, B301, B307, B602, ...), so when updating:

* Copy the ``pyqtgraph`` package folder from the upstream release, without
  ``examples/``.
* Copy ``util/colorama/`` from the previous version and import it relatively in
  ``util/cprint.py`` (upstream imports a top-level ``colorama``, which QGIS
  does not ship).
* Remove the packages the plugin does not use and that trigger blocking rules:
  ``console/``, ``flowchart/``, ``multiprocess/``, ``opengl/``,
  ``configfile.py`` and ``widgets/RemoteGraphicsView.py``. Remove their imports
  in ``__init__.py`` (``RemoteGraphicsView``, ``dbg`` and ``stack``), and replace
  the PySide-only ``_loadUiType`` in ``Qt/__init__.py`` by a stub.
* Run ``pixi exec bandit -r imodqgis -t B102,B301,B307,B602,B604,B605`` and
  ``pixi exec uv tool run detect-secrets scan imodqgis`` and make sure nothing
  is reported (``"results": {}``).
