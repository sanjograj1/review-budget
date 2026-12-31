import random

import pytest

from review_budget.policy import Policy
from review_budget.service import ReviewBudget
from review_budget.store import Store

PLAIN = {"customer": "Ada", "customer_email": "ada@mail.example", "requested_by": "ada@mail.example",
         "account_age_days": 400, "refunds_90d": 0, "hours_since_password_reset": 900}


@pytest.fixture
def facts():
    return dict(PLAIN)


@pytest.fixture
def make():
    def build(seed=1, **review):
        return ReviewBudget(Store(), Policy.load().with_review(**({"probe_rate": 0, "audit_rate": 0} | review)),
                            rng=random.Random(seed))
    return build
