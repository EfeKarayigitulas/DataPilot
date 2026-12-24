import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def csv_path(tmp_path_factory):
    p = tmp_path_factory.mktemp("d") / "t.csv"
    p.write_text("a,b,c\n1,x,2024-01-01\n2,y,2024-02-01\n3,x,2024-03-01\n4,y,2024-04-01\n")
    return str(p)
