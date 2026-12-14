"""Most tests need the challenge dataset (not shipped). Point ORCH_DATASET at it, or put it in ./dataset."""
import os
import unittest

DS = os.environ.get("ORCH_DATASET") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "dataset")


def require_dataset():
    if not os.path.exists(os.path.join(DS, "marketing_requests.csv")):
        raise unittest.SkipTest("dataset not found (%s); set ORCH_DATASET" % os.path.abspath(DS))
