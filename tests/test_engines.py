import tempfile
import unittest
from pathlib import Path
from core.audit import AuditLogger, clear_audit_events, read_audit_events
from engines.workflow_engine import WorkflowEngine
from engines.prediction_engine import PredictionEngine
from engines.code_engine import CodeIntelligenceEngine
from engines.classification_engine import ClassificationEngine

class EngineTests(unittest.TestCase):
    def test_workflow(self):
        result = WorkflowEngine().run("hello world", [
            {"name": "count", "action": "word_count", "params": {}}
        ])
        self.assertEqual(result["final_output"]["word_count"], 2)

    def test_prediction(self):
        result = PredictionEngine().forecast([1, 2, 3], 2)
        self.assertEqual(result["forecast"], [2.0, 2.0])

    def test_code_analysis(self):
        result = CodeIntelligenceEngine().analyze_python("def hello():\n    return 1")
        self.assertEqual(result["functions"][0]["name"], "hello")

    def test_risk_score(self):
        result = ClassificationEngine.rule_score({"impact": 5, "likelihood": 5})
        self.assertEqual(result["band"], "Critical")

    def test_audit_log_reader_by_module_and_all(self):
        with tempfile.TemporaryDirectory() as td:
            log_dir = Path(td)
            doc_logger = AuditLogger(module="document", log_path=log_dir / "document.jsonl")
            doc_logger.record(action="TEXT_EXTRACTED", target="sample.pdf", status="SUCCESS")

            loan_logger = AuditLogger(module="loan_processing", log_path=log_dir / "loan_processing.jsonl")
            loan_logger.record(action="VALIDATION_COMPLETED", target="4 docs", status="REVIEW_REQUIRED")

            doc_events = read_audit_events(module="document", log_dir=log_dir)
            self.assertEqual(len(doc_events), 1)
            self.assertEqual(doc_events[0]["action"], "TEXT_EXTRACTED")

            loan_events = read_audit_events(module="loan", log_dir=log_dir)
            self.assertEqual(len(loan_events), 1)
            self.assertEqual(loan_events[0]["action"], "VALIDATION_COMPLETED")

            all_events = read_audit_events(module=None, log_dir=log_dir)
            self.assertEqual(len(all_events), 2)

            removed = clear_audit_events(module=None, log_dir=log_dir)
            self.assertEqual(removed, 2)
            self.assertEqual(read_audit_events(module=None, log_dir=log_dir), [])

if __name__ == "__main__":
    unittest.main()
