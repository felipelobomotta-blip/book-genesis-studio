"""Distinguish exported drafts, outdated measurements and editorial approval."""
from pathlib import Path
import unittest

from studio.workbench import build_publication_checklist


class PublicationChecklistTests(unittest.TestCase):
    def checklist(self, **changes):
        completion = dict(chapters_saved=2, chapters_planned=2, chapters_missing=0,
                          editorial_approval="approved", is_complete=True, delivery_verified=True,
                          has_stale_epub=False, evaluations_current=True)
        completion.update(changes)
        return build_publication_checklist(
            Path.cwd(), completion=completion, delivery_status={"status": "delivered"},
            rubric={"floor": 8.7, "passed": True}, has_commercial_kit=True,
            hook_test={"options": ["A", "B"]}, evaluations_current=completion["evaluations_current"],
        )

    def test_exported_draft_still_needs_editorial_approval(self):
        self.assertTrue(self.checklist()["ready_to_publish"])
        result = self.checklist(editorial_approval="gates_not_met")
        self.assertFalse(result["ready_to_publish"])
        self.assertIn("Overall editorial approval", result["blocking_reasons"])

    def test_unmeasured_manual_book_does_not_claim_an_edit_after_evaluation(self):
        result = self.checklist(chapters_planned=None, editorial_approval="pending",
                                evaluations_current=False, is_complete=False, delivery_verified=False)
        items = {item["id"]: item for item in result["items"]}
        self.assertFalse(result["ready_to_publish"])
        self.assertEqual("Not yet measured", items["evaluations_current"]["detail"])
        self.assertNotIn("None", items["manuscript_chapters"]["detail"])
        self.assertFalse(items["editorial_rubric"]["ok"])

    def test_stale_rubric_and_incomplete_export_are_not_ready(self):
        for fields in ({"is_complete": False}, {"delivery_verified": False}, {"has_stale_epub": True},
                       {"chapters_saved": 1}, {"chapters_saved": 3},
                       {"editorial_approval": "stale", "evaluations_current": False}):
            with self.subTest(**fields):
                self.assertFalse(self.checklist(**fields)["ready_to_publish"])


if __name__ == "__main__":
    unittest.main()
