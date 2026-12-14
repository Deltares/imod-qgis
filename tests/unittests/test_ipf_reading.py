import numpy as np
import pandas as pd
import pytest

from imodqgis.ipf.reading import (
    read_associated_borehole,
    read_associated_header,
    read_associated_timeseries,
    read_ipf,
    read_ipf_header,
)


class TestCaseIpfBorehole:
    @pytest.fixture(autouse=True)
    def ipf_data(self, ipf_borehole_path):
        self.ipffile = ipf_borehole_path
        self.ipfdir = self.ipffile.parent
        self.associated = [txt.resolve() for txt in sorted(self.ipfdir.glob("*.txt"))]

    def test_read_ipf_header(self):
        nrow, ncol, colnames, indexcol, ext = read_ipf_header(self.ipffile)

        assert nrow == 4
        assert ncol == 3
        assert colnames == ['x', 'y', 'id']
        assert indexcol == 2
        assert ext == 'txt'

    def test_read_ipf(self):
        df, ext = read_ipf(self.ipffile)

        expected_colnames = np.array(["x", "y", "indexcolumn"], dtype=object)

        assert type(df) == pd.DataFrame
        assert np.all(df.columns.to_numpy() == expected_colnames)
        assert ext == 'txt'

        expected_x = np.array([139354, 146343, 144914, 141419])
        expected_y = np.array([376437, 390891, 386603, 381043])
        expected_indexcolum = np.array(["id_0", "id_1", "id_2", "id_3"])

        assert np.all(df['x'].to_numpy() == expected_x)
        assert np.all(df['y'].to_numpy() == expected_y)
        assert np.all(df['indexcolumn'] == expected_indexcolum)

    def test_read_associated_header(self):
        with open(self.associated[0]) as f:
            itype, nrow, usecols, colnames, na_values = read_associated_header(f)

        expected_nan = {"top": [1e20, "-"], "lithology": [1e20, "-"]}

        assert itype == 2
        assert nrow == 4
        assert np.all(usecols == np.array([0, 1]))
        assert colnames == ['top', 'lithology']
        assert na_values == expected_nan

    def test_read_associated_borehole(self):
        df = read_associated_borehole(self.associated[0])

        expected_top_values = np.array([0.0, -100.0, -200.0, -300.0])
        expected_lithology = np.array(["silt", "sandy loam", "clay", "silty clay"])

        assert list(df.columns) == ['top', 'lithology']
        assert df.shape == (4, 2)
        assert np.all(np.isclose(df['top'].to_numpy(), expected_top_values))
        assert np.all(df['lithology'].to_numpy() == expected_lithology)

    def test_read_associated_timeseries(self):
        with pytest.raises(ValueError):
            read_associated_timeseries(self.associated[0])


class TestCaseIpfTimeseries:
    @pytest.fixture(autouse=True)
    def ipf_data(self, ipf_timeseries_path):
        self.ipffile = ipf_timeseries_path
        self.ipfdir = self.ipffile.parent
        self.associated = [txt.resolve() for txt in sorted(self.ipfdir.glob("*.txt"))]

    def test_read_ipf_header(self):
        nrow, ncol, colnames, indexcol, ext = read_ipf_header(self.ipffile)

        assert nrow == 3
        assert ncol == 3
        assert colnames == ['x', 'y', 'id']
        assert indexcol == 2
        assert ext == 'txt'

    def test_read_ipf(self):
        df, ext = read_ipf(self.ipffile)

        expected_colnames = np.array(["x", "y", "indexcolumn"], dtype=object)

        assert type(df) == pd.DataFrame
        assert np.all(df.columns.to_numpy() == expected_colnames)
        assert ext == 'txt'

        expected_x = np.array([92530, 93100, 92840])
        expected_y = np.array([463930, 464580, 463680])
        expected_indexcolum = np.array(["B30F0059001", "B30F0217001", "B30F0222001"])

        assert np.all(df['x'].to_numpy() == expected_x)
        assert np.all(df['y'].to_numpy() == expected_y)
        assert np.all(df['indexcolumn'] == expected_indexcolum)

    def test_read_associated_header(self):
        with open(self.associated[0]) as f:
            itype, nrow, usecols, colnames, na_values = read_associated_header(f)

        expected_nan = {"time": [1e20, "-"], "head": [1e20, "-"]}

        assert itype == 1
        assert nrow == 95
        assert np.all(usecols == np.array([0, 1]))
        assert colnames == ['time', 'head']
        assert na_values == expected_nan

    def test_read_associated_timeseries(self):

        df = read_associated_timeseries(self.associated[0])

        assert list(df.columns) == ['time', 'head']
        assert df.shape == (95, 2)
        assert type(df.index) == pd.DatetimeIndex
        assert df.index.year[0] == 1952
        assert df.index.year[-1] == 1977

        # There is a column named "time", with time as strings, and the index is
        # called "time" as well.
        assert df['time'].iloc[0] == '19520814000000'
        assert df['time'].iloc[-1] == '19771214000000'

        assert df['head'].iloc[0] == -2.1
        assert df['head'].iloc[-1] == -1.25

    def test_read_associated_borehole(self):
        with pytest.raises(ValueError):
            read_associated_borehole(self.associated[0])
