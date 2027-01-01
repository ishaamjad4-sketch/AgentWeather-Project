import unittest

from workflow import weather_workflow


class WorkflowOrderTests(unittest.TestCase):
    def test_agents_follow_brief_order(self):
        edges = {(edge.source, edge.target) for edge in weather_workflow.get_graph().edges}
        self.assertTrue({("forecast", "alert"), ("alert", "drift"),
                         ("drift", "report")}.issubset(edges))
