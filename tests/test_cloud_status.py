import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from src.cloud_status import summarize


class CloudStatusTests(unittest.TestCase):
    def test_reports_missing_groups_and_models(self):
        project = Mock()
        project.name = "weather"
        project.get_feature_store.return_value.get_feature_groups.return_value = [
            SimpleNamespace(name="history", version=1),
            SimpleNamespace(name="live", version=2),
        ]
        project.get_model_registry.return_value.get_models.return_value = []
        result = summarize(project, [("history", 1), ("live", 1)], "forecast")
        self.assertEqual([g["present"] for g in result["feature_groups"]], [True, False])
        self.assertEqual(result["registered_model_versions"], 0)
        project.get_model_registry.return_value.get_models.assert_called_once_with(name="forecast")

    def test_counts_registered_versions(self):
        project = Mock()
        project.name = "weather"
        project.get_feature_store.return_value.get_feature_groups.return_value = []
        project.get_model_registry.return_value.get_models.return_value = [object(), object()]
        self.assertEqual(summarize(project, [], "forecast")["registered_model_versions"], 2)


if __name__ == "__main__":
    unittest.main()
