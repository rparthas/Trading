"""Tests for strategy version comparison."""

from datetime import date
from data.version_comparison import StrategyVersionComparator, PromotionController


class TestStrategyVersionComparison:
    def test_promotion_lifecycle(self):
        controller = PromotionController()
        request = controller.request_promotion("1.0.0", "1.1.0", {"evidence": "test"})
        assert request["status"] == "pending_approval"
        assert request["approved"] is False
        approved = controller.approve_promotion("req-1")
        assert approved["status"] == "approved"
        rejected = controller.reject_promotion("req-2")
        assert rejected["status"] == "rejected"


class TestComparator:
    def test_comparator_init(self):
        comparator = StrategyVersionComparator()
        assert comparator is not None
