#!/usr/bin/env bash
# Runs inside a qgis/qgis docker container (see test_docker.sh): installs the
# plugin dependencies, enables the plugin in a QGIS profile, and runs pytest
# inside QGIS.
set -euo pipefail

echo "Installing plugin dependencies"
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
    python3-pandas > /dev/null

echo "Setting up QGIS profile with the imodqgis plugin enabled"
qgis_setup.sh imodqgis

# qgis_setup.sh always writes the QGIS3 profile, but QGIS 4 reads
# ~/.local/share/QGIS/QGIS4/profiles/default/QGIS/QGIS4.ini.
QGIS_MAJOR=$(python3 -c "from qgis.core import Qgis; print(Qgis.versionInt() // 10000)")
if [ "${QGIS_MAJOR}" != "3" ]; then
    QGIS_DIR=/root/.local/share/QGIS
    mv "${QGIS_DIR}/QGIS3" "${QGIS_DIR}/QGIS${QGIS_MAJOR}"
    mv "${QGIS_DIR}/QGIS${QGIS_MAJOR}/profiles/default/QGIS/QGIS3.ini" \
        "${QGIS_DIR}/QGIS${QGIS_MAJOR}/profiles/default/QGIS/QGIS${QGIS_MAJOR}.ini"
fi

export PYTHONPATH="/tests_directory:/tests_directory/tests:${PYTHONPATH:-}"
cd /tests_directory
python3 scripts/qgis_test_runner.py
