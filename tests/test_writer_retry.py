import unittest
from unittest.mock import Mock, patch

import pandas as pd

from src.hops_feature_writer import _insert_with_retry


class WriterRetryTests(unittest.TestCase):
    def test_retries_transient_hdfs_error(self):
        group = Mock()
        group.insert.side_effect = [
            OSError("Kernel error -> Generic HdfsObjectStore error"),
            None,
        ]
        with patch("src.hops_feature_writer.time.sleep") as sleep:
            _insert_with_retry(group, pd.DataFrame({"id": [1]}))
        self.assertEqual(group.insert.call_count, 2)
        sleep.assert_called_once_with(15.0)

    def test_schema_error_is_not_retried(self):
        group = Mock()
        group.insert.side_effect = ValueError("Features are not compatible with Feature Group schema")
        with patch("src.hops_feature_writer.time.sleep") as sleep:
            with self.assertRaises(ValueError):
                _insert_with_retry(group, pd.DataFrame({"id": [1]}))
        self.assertEqual(group.insert.call_count, 1)
        sleep.assert_not_called()

    def test_persistent_transient_error_exhausts_attempts(self):
        group = Mock()
        group.insert.side_effect = OSError("Generic HdfsObjectStore error")
        with patch("src.hops_feature_writer.time.sleep"), self.assertRaises(RuntimeError):
            _insert_with_retry(group, pd.DataFrame({"id": [1]}))
        self.assertEqual(group.insert.call_count, 3)


if __name__ == "__main__":
    unittest.main()
