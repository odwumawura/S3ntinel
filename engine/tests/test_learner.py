import unittest
import json
from pathlib import Path
from s3ntinel.config import Settings
from s3ntinel.brain.learner import JournalLearner, LearnedInsight


class TestJournalLearner(unittest.TestCase):
    def setUp(self):
        self.s = Settings()
        self.learner = JournalLearner(self.s)
        self.learner.factory_reset()

    def tearDown(self):
        self.learner.factory_reset()

    def test_gated_by_default(self):
        # 1. By default, learning must be strictly OFF
        st = self.learner.load_insights_state()
        self.assertFalse(st["learning_enabled"])
        self.assertEqual(self.learner.get_learned_prompt_addon(), "")

    def test_toggle_and_adoption_lifecycle(self):
        # 2. Toggle ON
        self.learner.toggle_learning(True)
        st = self.learner.load_insights_state()
        self.assertTrue(st["learning_enabled"])

        # Manually inject a proposed insight to test the adoption gate
        insight = LearnedInsight(
            insight_id="TEST-INSIGHT-01",
            category="indicator",
            pattern="High RSI > 70 long breakouts fail 80% of the time.",
            sample_size=15,
            loss_rate_pct=80.0,
            proposed_rule="VETO breakout signals if 1h RSI > 70.",
            status="PROPOSED",
        )
        st["insights"].append(insight.to_dict())
        self.learner.save_insights_state(st)

        # Still empty prompt addon because it's only PROPOSED (Human hasn't approved it!)
        self.assertEqual(self.learner.get_learned_prompt_addon(), "")

        # Human approves and adopts the insight
        ok = self.learner.adopt_insight("TEST-INSIGHT-01")
        self.assertTrue(ok)

        addon = self.learner.get_learned_prompt_addon()
        self.assertIn("EMPIRICALLY LEARNED LESSONS", addon)
        self.assertIn("VETO breakout signals if 1h RSI > 70", addon)

        # Factory reset wipes all and restores pristine baseline
        self.learner.factory_reset()
        self.assertFalse(self.learner.load_insights_state()["learning_enabled"])
        self.assertEqual(self.learner.get_learned_prompt_addon(), "")


if __name__ == "__main__":
    unittest.main()
