import sqlite3

import pytest

from mock_data import build_db, write_sanctions
from tools import load_sanctions


@pytest.fixture()
def mock_dir(tmp_path):
    build_db(tmp_path / "suppliers.db")
    write_sanctions(tmp_path / "sanctions.csv")
    return tmp_path


@pytest.fixture()
def conn(mock_dir):
    c = sqlite3.connect(mock_dir / "suppliers.db")
    yield c
    c.close()


@pytest.fixture()
def sanctions(mock_dir):
    return load_sanctions(mock_dir / "sanctions.csv")
