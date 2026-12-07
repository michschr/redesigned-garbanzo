"""One pytest case per evaluation scenario. The scenarios live in company_os.evals."""
import pytest

from company_os.evals import SCENARIOS, Lab


@pytest.mark.parametrize("fn", SCENARIOS, ids=lambda f: f.__name__)
def test_scenario(fn):
    lab = Lab()
    try:
        fn(lab)
    finally:
        lab.close()
