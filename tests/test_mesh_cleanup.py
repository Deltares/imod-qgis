from qgis.core import QgsProject


def test_mesh_fixture_registers_layer(request):
    project = QgsProject.instance()
    existing = set(project.mapLayers())
    added = []

    def check_cleanup():
        assert added
        assert set(project.mapLayers()) == existing

    request.addfinalizer(check_cleanup)
    mesh = request.getfixturevalue("mesh_layer")
    added.append(mesh.id())
    assert project.mapLayer(mesh.id()) is mesh
