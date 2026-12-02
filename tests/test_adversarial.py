"""Tests for adversarial scenarios."""

from strategy.adversarial import AdversarialTestRunner, AdversarialScenario


class TestAdversarial:
    def test_run_all_scenarios(self):
        runner = AdversarialTestRunner()
        results = runner.run_all()
        assert len(results) > 0
        for r in results:
            assert r.passed is True

    def test_unknown_scenario_type(self):
        scenario = AdversarialScenario(
            name="test",
            description="test",
            scenario_type="unknown_type",
        )
        runner = AdversarialTestRunner()
        result = runner.run_scenario(scenario)
        assert result.passed is False
        assert result.error is not None
