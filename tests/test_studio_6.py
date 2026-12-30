"""Regression & integration tests for Audit Fixes (P1-P5), Studio 6.0 Workbench,
Collaborative Checkpoints, and Windows Long-Path installation.
"""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/book-genesis/scripts"
for p in (ROOT, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from autonomous_book import BookWorkflow
from runner.distribution import install_suite, verify_install
from studio.runner_manager import StudioRunnerManager
from studio.server import create_server
from studio.workbench import prepare_author_repair_cycle
from verify_book import verify_book
from workflow_roles import validate_json
from workflow_state import digest, encoded, freeze, read_json, verify_execution

sys.path.insert(0, str(ROOT / "tests"))
from test_autonomous_workflow import COMMAND as WF_COMMAND, fixture_response, receipt_transport


def _req(url: str, *, method: str = "GET", payload: dict | None = None) -> tuple[int, dict | str]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw)
            except ValueError:
                return resp.status, raw
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        try:
            return err.code, json.loads(raw)
        except ValueError:
            return err.code, raw


class Studio6Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="bg-s6-"))
        self.books = self.tmp / "books"
        self.books.mkdir(parents=True, exist_ok=True)
        self.server = create_server(
            self.books,
            port=0,
            workbench_transport=self._fake_workbench_transport,
        )
        import threading
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    @staticmethod
    def _fake_workbench_transport(packet_text: str, schema: dict) -> dict:
        props = schema.get("properties") or {}
        if "rewritten_passage" in props:
            return {
                "rewritten_passage": "The brass lock clicked twice in the dark corridor before she lowered the lantern.",
                "rationale": "Sharpens sensory sound and physical pacing.",
                "continuity_notes": "Preserves lantern custody and corridor setting.",
            }
        return {
            "reply": "Focus Chapter 1's closing turn on Elena hiding the ledgers before Marco enters.",
            "referenced_chapters": ["chapter-01.md"],
            "action_suggestions": ["Tighten Elena's motive in the middle beat."],
        }

    def _seed_book(self, slug: str, *, chapters: int = 1, planned: int = 6) -> Path:
        book_dir = self.books / slug
        (book_dir / ".book-genesis").mkdir(parents=True, exist_ok=True)
        (book_dir / "manuscript/chapters").mkdir(parents=True, exist_ok=True)
        (book_dir / "artifacts").mkdir(parents=True, exist_ok=True)
        (book_dir / "evaluations").mkdir(parents=True, exist_ok=True)
        (book_dir / "work").mkdir(parents=True, exist_ok=True)
        (book_dir / ".book-genesis/project.json").write_text(json.dumps({
            "schema_version": 2,
            "host": "codex",
            "collaboration": "autonomous",
            "collaboration_mode": "autonomous",
            "language": "English",
            "idea": "A watchmaker finds a second pulse inside an heirloom clock.",
            "title": "The Second Pulse",
            "author_name": "Claire Vance",
            "model": "gpt-5.6-luna",
            "effort": "high",
            "autonomous_contract": {"chapters": planned, "min_words": 1000, "max_words": 4000, "quality_target": 8.5},
        }), encoding="utf-8")
        (book_dir / "work/book-metadata.json").write_text(json.dumps({"title": "The Second Pulse", "genre": "Mystery"}), encoding="utf-8")
        for idx in range(1, chapters + 1):
            (book_dir / f"manuscript/chapters/chapter-{idx:02d}.md").write_text(
                f"# Chapter {idx}: Clockwork\n\nThe brass lock clicked in the quiet shop while Elena watched.\n",
                encoding="utf-8",
            )
        return book_dir

    def test_p1_stale_epub_with_blocked_or_zero_chapters_never_marks_complete(self) -> None:
        book_dir = self._seed_book("blocked-epub", chapters=0, planned=24)
        (book_dir / "delivery").mkdir(parents=True, exist_ok=True)
        (book_dir / "delivery/old-stale.epub").write_bytes(b"stale-epub-bytes")
        (book_dir / ".book-genesis/workflow.json").write_text(json.dumps({
            "schema_version": 1, "phase": 0, "status": "blocked", "error": "Interrupted run", "steps": {},
        }), encoding="utf-8")

        st, listing = _req(f"{self.base}/api/books")
        self.assertEqual(200, st)
        row = next(b for b in listing["books"] if b["slug"] == "blocked-epub")
        self.assertTrue(row["has_epub"])
        self.assertTrue(row["has_stale_epub"])
        self.assertFalse(row["is_complete"])
        self.assertFalse(row["delivery_verified"])
        self.assertEqual("blocked", row["execution_state"])

        st, detail = _req(f"{self.base}/api/books/blocked-epub")
        self.assertEqual(200, st)
        self.assertFalse(detail["completion"]["is_complete"])
        self.assertTrue(detail["completion"]["has_stale_epub"])
        self.assertEqual("stale_epub", detail["completion"]["delivery_state"])

    def test_p2_separates_draft_and_final_panels_and_p3_detects_same_word_count_edit(self) -> None:
        book_dir = self._seed_book("critics-sha", chapters=1, planned=1)
        ch_path = book_dir / "manuscript/chapters/chapter-01.md"
        ch_digest = sha256(ch_path.read_bytes()).hexdigest()

        (book_dir / "evaluations/draft-check-01.json").write_text(json.dumps({
            "scope": "Draft Ch. 1", "chapters": ["chapter-01.md"], "yes": 2, "passed": False,
            "reports": [
                {"reader": "Primary", "turn_page": "yes", "felt": {"emotion": "curious", "reason": "good"}},
                {"reader": "Hostile", "turn_page": "unsure", "felt": {"emotion": "skeptical", "reason": "unclear"}},
                {"reader": "Adjacent", "turn_page": "no", "felt": {"emotion": "flat", "reason": "slow"}},
            ],
        }), encoding="utf-8")
        (book_dir / "evaluations/final-measurement.json").write_text(json.dumps({
            "number": 1, "sources": {"chapter-01.md": ch_digest}, "passed": True,
            "panels": [{
                "scope": "Final revised Ch. 1", "chapters": ["chapter-01.md"], "yes": 4, "passed": True,
                "reports": [{"reader": "Primary", "turn_page": "yes", "felt": {"emotion": "engaged", "reason": "crisp"}}],
            }],
            "rubric": {"floor": 8.6, "weighted": 8.8, "calibration": -0.8, "passed": True, "dimensions": []},
            "audit": {"data": {"verdict": "pass", "ending_resolved": True, "findings": [{"summary": "Check date in scene 1."}]}},
            "issue_ledger": {"open": []},
        }), encoding="utf-8")

        st, detail = _req(f"{self.base}/api/books/critics-sha")
        self.assertEqual(200, st)
        self.assertEqual(1, len(detail["current_panels"]))
        self.assertTrue(detail["current_panels"][0]["is_final"])
        self.assertEqual(1, len(detail["historical_panels"]))
        self.assertEqual("draft", detail["historical_panels"][0]["stage"])
        self.assertTrue(detail["completion"]["evaluations_current"])
        old_sha = detail["chapters"][0]["sha256"]
        old_words = detail["chapters"][0]["words"]

        # Swap one word without changing word count -> SHA-256 changes, evaluations marked stale
        updated_text = ch_path.read_text(encoding="utf-8").replace("quiet", "silent")
        st, saved = _req(
            f"{self.base}/api/books/critics-sha/chapters/chapter-01.md",
            method="POST",
            payload={"content": updated_text, "note": "Same word count tweak"},
        )
        self.assertEqual(200, st)
        self.assertNotEqual(old_sha, saved["sha256"])

        st, detail2 = _req(f"{self.base}/api/books/critics-sha")
        self.assertEqual(200, st)
        self.assertEqual(old_words, detail2["chapters"][0]["words"])
        self.assertNotEqual(old_sha, detail2["chapters"][0]["sha256"])
        self.assertFalse(detail2["completion"]["evaluations_current"])
        self.assertTrue(detail2["completion"]["author_edited"])

        # Restore previous snapshot cleanly
        rev_id = detail2["workbench"]["revisions"][0]["id"]
        st, restored = _req(
            f"{self.base}/api/books/critics-sha/restore",
            method="POST",
            payload={"chapter": "chapter-01.md", "revision_id": rev_id, "which": "before"},
        )
        self.assertEqual(200, st)
        self.assertIn("quiet shop", ch_path.read_text(encoding="utf-8"))

    def test_workbench_rewrite_chat_artifacts_and_security(self) -> None:
        book_dir = self._seed_book("workbench-book", chapters=1, planned=6)
        (book_dir / "artifacts/03-characters.md").write_text(
            "## Elena Cruz\n- Role: Protagonist\n- Arc: Grief to agency\n- Relationships: Estranged sister of Marco\n\n"
            "## Marco Cruz\n- Role: Antagonist\n",
            encoding="utf-8",
        )
        (book_dir / "artifacts/06-emotional-curve.md").write_text("Chapter 1: Rising unease at dusk\n", encoding="utf-8")
        (book_dir / "work/approved-plan.json").write_text(json.dumps({
            "writer_facts": "Elena is 34.",
            "chapters": [{"number": 1, "title": "Clockwork", "point_of_view": "Elena", "events": "Finds ring", "arc_change": "Doubt"}],
            "promises": [],
        }), encoding="utf-8")

        before_chapter = (book_dir / "manuscript/chapters/chapter-01.md").read_text(encoding="utf-8")
        st, proposal = _req(
            f"{self.base}/api/books/workbench-book/rewrite",
            method="POST",
            payload={"chapter": "chapter-01.md", "selected_text": "The brass lock clicked in the quiet shop", "instruction": "sharpen sound"},
        )
        self.assertEqual(200, st)
        self.assertIn("The brass lock clicked twice", proposal["rewritten_passage"])
        self.assertEqual(before_chapter, (book_dir / "manuscript/chapters/chapter-01.md").read_text(encoding="utf-8"))

        st, chat_res = _req(
            f"{self.base}/api/books/workbench-book/chat",
            method="POST",
            payload={"message": "How should Chapter 1 end?"},
        )
        self.assertEqual(200, st)
        self.assertEqual(2, len(chat_res["messages"]))
        self.assertEqual(before_chapter, (book_dir / "manuscript/chapters/chapter-01.md").read_text(encoding="utf-8"))

        st, detail = _req(f"{self.base}/api/books/workbench-book")
        self.assertEqual(200, st)
        self.assertEqual(2, len(detail["workbench"]["characters"]["cards"]))
        self.assertEqual(1, len(detail["workbench"]["timeline"]["chapters"]))
        self.assertEqual(1, len(detail["workbench"]["emotional_curve"]["series"]))
        self.assertGreaterEqual(len(detail["workbench"]["checklist"]["items"]), 5)

        # Traversal & bad filename rejection
        st, _ = _req(f"{self.base}/api/books/workbench-book/chapters/..%2Fproject.json", method="POST", payload={"content": "x"})
        self.assertIn(st, (400, 404))

    def test_p5_collaborative_checkpoints_and_title_lock_end_to_end(self) -> None:
        st, created = _req(f"{self.base}/api/books", method="POST", payload={
            "idea": "A cartographer maps a vanishing island before dawn rises.",
            "title": "Cartographer Zero",
            "lock_title": True,
            "author": "Test Author",
            "language": "English",
            "preset": "pilot",
            "mode": "collaborative",
            "checkpoints": ["phase_0_premise"],
            "quality_target": 7.5,
            "auto_start": False,
        })
        self.assertEqual(201, st)
        book_dir = Path(created["path"])
        cfg = read_json(book_dir / ".book-genesis/project.json")
        self.assertEqual("collaborative", cfg["collaboration_mode"])
        self.assertTrue(cfg["lock_title"])
        self.assertEqual(["phase_0_premise"], cfg["checkpoint_gates"])

        def intake_transport(root, call_id, packet, command_json):
            folder = root / "work/host-calls" / call_id
            folder.mkdir(parents=True, exist_ok=True)
            cmd_obj = json.loads(command_json)
            schema_path = Path(cmd_obj["argv"][cmd_obj["argv"].index("--output-schema") + 1])
            schema = read_json(schema_path)
            props = schema["properties"]
            data = {
                "book": {
                    **{k: "Speculative adventure for adult readers." for k in props["book"]["properties"]},
                    "title": "Model Suggested Different Title",
                    "genre": "Speculative",
                },
                "contract": {k: "A cartographer surveys a vanishing island before tide erases it." for k in props["contract"]["properties"]},
                "files": {name: f"# {name}\n\nSurvey notes for a disappearing archipelago." for name in props["files"]["properties"]},
            }
            for name, content in {
                "packet": packet.read_bytes(), "response": encoded(data),
                "stdout": b"ok\n", "stderr": b"model: gpt-5.6-luna\nreasoning effort: high\n",
            }.items():
                (folder / name).write_bytes(content)
            res = {
                "schema_version": 1, "call_id": call_id, "status": "completed", "exit_code": 0,
                **{name + "_sha256": digest((folder / name).read_bytes()) for name in ("packet", "response", "stdout", "stderr")},
            }
            (folder / "receipt.json").write_bytes(encoded(res))
            return res

        cmd = {"argv": ["fixture", "exec", "-o", "{output}", "-"], "timeout_seconds": 30}
        wf = BookWorkflow(book_dir, cmd, chapters=6, min_words=1000, max_words=5000, quality_target=7.5, transport=intake_transport)
        code = wf.run()
        self.assertEqual(0, code)
        journal = read_json(book_dir / ".book-genesis/workflow.json")
        self.assertEqual("awaiting_approval", journal["status"])
        self.assertEqual("phase_0_premise", journal["pending_checkpoint"])
        # Locked title preserved instead of model suggestion
        meta = read_json(book_dir / "work/book-metadata.json")
        self.assertEqual("Cartographer Zero", meta["title"])
        intake_pkt = (book_dir / "work/workflow/intake/packet.md").read_text(encoding="utf-8")
        self.assertIn("Cartographer Zero", intake_pkt)

        # Approve via API without auto-resume (no local CLI needed in unit test)
        st, app_res = _req(
            f"{self.base}/api/books/{created['slug']}/approve-checkpoint",
            method="POST",
            payload={"gate": "phase_0_premise", "resume": False},
        )
        self.assertEqual(200, st)
        self.assertTrue(app_res["approvals"]["approved"]["phase_0_premise"])

    @unittest.skipUnless(os.name == "nt", "Windows long-path behavior test")
    def test_windows_long_path_install_and_verify(self) -> None:
        deep_dest = self.tmp / ("seg_" + "x" * 165) / "nested" / "skills"
        self.assertGreaterEqual(len(str(deep_dest)), 195)
        res = install_suite("codex", destination=deep_dest)
        self.assertTrue(res["ok"], res["errors"])
        ver = verify_install("codex", destination=deep_dest)
        self.assertTrue(ver["ok"], ver["errors"])
        shutil.rmtree(Path("\\\\?\\" + str(deep_dest.parent.parent)), ignore_errors=True)

    def test_authorial_chapter_crud_conflict_guard_and_windows_restore_bytes(self) -> None:
        st, created = _req(f"{self.base}/api/books", method="POST", payload={
            "idea": "A letter arrives one day before it was written.",
            "title": "The Last Hour",
            "author": "Test Author",
            "language": "Portuguese (Brazil)",
            "preset": "pilot",
            "mode": "authorial",
            "auto_start": False,
        })
        self.assertEqual(201, st)
        slug = created["slug"]
        book_dir = Path(created["path"])

        # Defect #1: Authorial workspace with 0 chapters creates and persists chapter-01.md cleanly.
        st, ch1 = _req(f"{self.base}/api/books/{slug}/chapters", method="POST", payload={
            "title": "A última hora",
            "content": "A carta chegou um dia antes de ser escrita.",
        })
        self.assertEqual(201, st)
        self.assertEqual("chapter-01.md", ch1["file"])
        ch1_path = book_dir / "manuscript/chapters/chapter-01.md"
        raw_ch1 = ch1_path.read_bytes()
        self.assertNotIn(b"\r\n", raw_ch1)
        self.assertEqual(ch1["sha256"], sha256(raw_ch1).hexdigest())

        st, detail = _req(f"{self.base}/api/books/{slug}")
        self.assertEqual(200, st)
        self.assertEqual(1, len(detail["chapters"]))
        self.assertEqual(ch1["sha256"], detail["chapters"][0]["sha256"])

        # Multi-tab optimistic concurrency guard (Defect #2)
        st, edited = _req(f"{self.base}/api/books/{slug}/chapters/chapter-01.md", method="POST", payload={
            "content": "# A última hora\n\nVersão editada na aba A.\n",
            "expected_sha256": ch1["sha256"],
        })
        self.assertEqual(200, st)
        self.assertNotIn(b"\r\n", ch1_path.read_bytes())

        st, conflict = _req(f"{self.base}/api/books/{slug}/chapters/chapter-01.md", method="POST", payload={
            "content": "# A última hora\n\nAba B sobrescrevendo sem ver.\n",
            "expected_sha256": ch1["sha256"],  # stale sha from Tab A's previous state!
        })
        self.assertEqual(409, st)
        self.assertIn("CONFLICT", conflict["error"])
        self.assertIn("aba A", ch1_path.read_text(encoding="utf-8"))

        # Defect #4: Windows restore must keep exact original bytes and clear stale state when matched to baseline
        (book_dir / "evaluations").mkdir(parents=True, exist_ok=True)
        (book_dir / "evaluations/final-measurement.json").write_text(json.dumps({
            "number": 1, "sources": {"chapter-01.md": sha256(raw_ch1).hexdigest()}, "passed": True,
            "panels": [], "rubric": {"floor": 8.6, "weighted": 8.7, "calibration": -0.8, "passed": True, "dimensions": []},
            "audit": {"data": {"verdict": "pass", "ending_resolved": True, "findings": []}}, "issue_ledger": {"open": []},
        }), encoding="utf-8")

        st, detail_stale = _req(f"{self.base}/api/books/{slug}")
        self.assertFalse(detail_stale["completion"]["evaluations_current"])
        self.assertTrue(detail_stale["completion"]["author_edited"])

        st, revs = _req(f"{self.base}/api/books/{slug}/revisions?chapter=chapter-01.md")
        self.assertEqual(200, st)
        st, restored = _req(f"{self.base}/api/books/{slug}/restore", method="POST", payload={
            "chapter": "chapter-01.md",
            "revision_id": revs["revisions"][0]["id"],
            "which": "before",
        })
        self.assertEqual(200, st)
        self.assertEqual(raw_ch1, ch1_path.read_bytes())
        self.assertEqual(sha256(raw_ch1).hexdigest(), restored["sha256"])

        st, detail_restored = _req(f"{self.base}/api/books/{slug}")
        self.assertEqual(200, st)
        self.assertFalse(detail_restored["completion"]["author_edited"])
        self.assertTrue(detail_restored["completion"]["evaluations_current"])

        # Chapter Duplicate, Reorder, Delete
        st, dup = _req(f"{self.base}/api/books/{slug}/chapters/chapter-01.md/duplicate", method="POST", payload={})
        self.assertEqual(201, st)
        self.assertEqual("chapter-02.md", dup["file"])
        st, reordered = _req(f"{self.base}/api/books/{slug}/chapters/reorder", method="POST", payload={
            "order": ["chapter-02.md", "chapter-01.md"],
        })
        self.assertEqual(200, st)
        self.assertEqual(["chapter-01.md", "chapter-02.md"], reordered["order"])
        st, deleted = _req(f"{self.base}/api/books/{slug}/chapters/chapter-02.md/delete", method="POST", payload={})
        self.assertEqual(200, st)
        self.assertEqual(1, deleted["remaining_count"])

    def test_collaborative_full_journey_and_post_export_repair_cycle(self) -> None:
        st, created = _req(f"{self.base}/api/books", method="POST", payload={
            "idea": "A courier must return a stolen letter and confess before nightfall.",
            "title": "The Courier Confession",
            "lock_title": True,
            "author": "QA Author",
            "language": "English",
            "preset": "pilot",
            "model": "exact-test-model",
            "chapters": 2,
            "min_words": 240,
            "max_words": 600,
            "mode": "collaborative",
            "checkpoints": ["phase_0_premise", "phase_2_outline", "ch1_opening"],
            "auto_start": False,
        })
        self.assertEqual(201, st)
        slug = created["slug"]
        book_dir = Path(created["path"])
        transport = receipt_transport(fixture_response)

        def run_once():
            return BookWorkflow(book_dir, WF_COMMAND, chapters=2, min_words=240, max_words=600, transport=transport).run()

        # Stop at each of the 3 checkpoints cleanly and approve via API
        self.assertEqual(0, run_once())
        self.assertEqual("phase_0_premise", read_json(book_dir / ".book-genesis/workflow.json")["pending_checkpoint"])
        st, _ = _req(f"{self.base}/api/books/{slug}/approve-checkpoint", method="POST", payload={"gate": "phase_0_premise", "resume": False})
        self.assertEqual(200, st)

        self.assertEqual(0, run_once())
        self.assertEqual("phase_2_outline", read_json(book_dir / ".book-genesis/workflow.json")["pending_checkpoint"])
        st, _ = _req(f"{self.base}/api/books/{slug}/approve-checkpoint", method="POST", payload={"gate": "phase_2_outline", "resume": False})
        self.assertEqual(200, st)

        self.assertEqual(0, run_once())
        self.assertEqual("ch1_opening", read_json(book_dir / ".book-genesis/workflow.json")["pending_checkpoint"])
        st, _ = _req(f"{self.base}/api/books/{slug}/approve-checkpoint", method="POST", payload={"gate": "ch1_opening", "resume": False})
        self.assertEqual(200, st)

        self.assertEqual(0, run_once())
        self.assertEqual(8, read_json(book_dir / ".book-genesis/workflow.json")["phase"])
        self.assertEqual("delivered", verify_book(book_dir, "evaluations/final-reader-index.json")["delivery"]["status"])
        self.assertEqual("verified", verify_execution(book_dir, required_phase=8)["status"])

        # Defect #3: Author edits exported Chapter 1 -> EPUB becomes stale -> repair cycle re-evaluates & re-exports!
        ch1_path = book_dir / "manuscript/chapters/chapter-01.md"
        edited_prose = "# Chapter 1\n\n" + ("The courier chose to confess openly. " * 16) + "\n\n" + ("The recipient nodded softly at the threshold. " * 14)
        st, saved = _req(f"{self.base}/api/books/{slug}/chapters/chapter-01.md", method="POST", payload={
            "content": edited_prose,
            "note": "Post-export author polish",
        })
        self.assertEqual(200, st)

        st, stale_detail = _req(f"{self.base}/api/books/{slug}")
        self.assertFalse(stale_detail["completion"]["is_complete"])
        self.assertTrue(stale_detail["completion"]["has_stale_epub"])

        # Also verify StudioRunnerManager.start_or_resume does NOT short-circuit completed stale books anymore!
        called_cmds: list[list[str]] = []
        mgr = StudioRunnerManager(self.books, command_builder=lambda p: called_cmds.append([str(p)]) or [sys.executable, "-c", "pass"])
        mgr.start_or_resume(slug, book_dir, default_contract={"chapters": 2, "min_words": 240, "max_words": 600, "quality_target": 8.5}, default_models={"codex": "gpt-5.6-luna"})
        self.assertEqual(1, len(called_cmds))
        wf_after_prep = read_json(book_dir / ".book-genesis/workflow.json")
        self.assertEqual(5, wf_after_prep["phase"])
        self.assertIsNotNone(wf_after_prep.get("author_measure_number"))

        # Complete the repaired workflow with simulated transport & verify delivery + execution receipt!
        self.assertEqual(0, run_once())
        wf_repaired = read_json(book_dir / ".book-genesis/workflow.json")
        self.assertEqual(8, wf_repaired["phase"])
        self.assertEqual("completed", wf_repaired["status"])
        self.assertEqual("verified", verify_execution(book_dir, required_phase=8)["status"])
        ver_repaired = verify_book(book_dir, "evaluations/final-reader-index.json")
        self.assertEqual("delivered", ver_repaired["delivery"]["status"])
        self.assertEqual("current", ver_repaired["reviews"]["status"])

        st, repaired_detail = _req(f"{self.base}/api/books/{slug}")
        self.assertTrue(repaired_detail["completion"]["is_complete"])
        self.assertFalse(repaired_detail["completion"]["has_stale_epub"])
        self.assertFalse(repaired_detail["completion"]["author_edited"])

        # Second consecutive edit (reorder via API) + second full repair cycle!
        st, reordered = _req(f"{self.base}/api/books/{slug}/chapters/reorder", method="POST", payload={
            "order": ["chapter-02.md", "chapter-01.md"],
        })
        self.assertEqual(200, st)
        st, stale2 = _req(f"{self.base}/api/books/{slug}")
        self.assertTrue(stale2["completion"]["has_stale_epub"])
        self.assertTrue(stale2["completion"]["author_edited"])

        prep2 = prepare_author_repair_cycle(book_dir)
        self.assertEqual(2, prep2["repair_seq"])
        self.assertEqual(101, prep2["measure_number"])
        self.assertEqual(0, run_once())
        self.assertEqual("verified", verify_execution(book_dir, required_phase=8)["status"])
        self.assertEqual("delivered", verify_book(book_dir, "evaluations/final-reader-index.json")["delivery"]["status"])

    def test_simultaneous_concurrent_writes_return_strict_200_409_without_lost_history(self) -> None:
        import threading
        book_dir = self._seed_book("race-book", chapters=1, planned=4)
        empty_dir = self._seed_book("race-empty", chapters=0, planned=4)
        ch_path = book_dir / "manuscript/chapters/chapter-01.md"

        # Simultaneous first-chapter creations from two tabs both seeing 0 chapters -> strict [201, 409]
        b0 = threading.Barrier(2)
        c_statuses: list[int] = []
        c_lock = threading.Lock()

        def create_worker(idx: int) -> None:
            b0.wait()
            st, _ = _req(f"{self.base}/api/books/race-empty/chapters", method="POST", payload={
                "title": f"Tab {idx}", "content": f"Content {idx}", "expected_chapter_count": 0,
            })
            with c_lock:
                c_statuses.append(st)

        threads0 = [threading.Thread(target=create_worker, args=(i,)) for i in (1, 2)]
        for th in threads0:
            th.start()
        for th in threads0:
            th.join()
        self.assertEqual([201, 409], sorted(c_statuses))
        self.assertEqual(1, len(list((empty_dir / "manuscript/chapters").glob("chapter-*.md"))))

        # Five consecutive rounds of simultaneous edits to chapter-01.md -> strictly [200, 409] each round
        for r in range(5):
            st, detail = _req(f"{self.base}/api/books/race-book")
            self.assertEqual(200, st)
            base_sha = detail["chapters"][0]["sha256"]
            barrier = threading.Barrier(2)
            statuses: list[int] = []
            winners: list[str] = []
            lock = threading.Lock()

            def save_worker(tag: str) -> None:
                barrier.wait()
                code, body = _req(
                    f"{self.base}/api/books/race-book/chapters/chapter-01.md",
                    method="POST",
                    payload={
                        "content": f"# Chapter 1\n\nConcurrent round {r} winner {tag}.\n",
                        "expected_sha256": base_sha,
                        "note": f"round-{r}-{tag}",
                    },
                )
                with lock:
                    statuses.append(code)
                    if code == 200:
                        winners.append(tag)

            t1 = threading.Thread(target=save_worker, args=("A",))
            t2 = threading.Thread(target=save_worker, args=("B",))
            t1.start()
            t2.start()
            t1.join()
            t2.join()

            self.assertEqual([200, 409], sorted(statuses), f"Round {r} got {statuses}")
            self.assertEqual(1, len(winners))
            self.assertIn(f"winner {winners[0]}", ch_path.read_text(encoding="utf-8"))

        st, revs = _req(f"{self.base}/api/books/race-book/revisions?chapter=chapter-01.md")
        self.assertEqual(200, st)
        self.assertEqual(5, len(revs["revisions"]))

    def test_reordered_chapter_rejects_stale_delete(self) -> None:
        folder = self._seed_book("tabs-reorder", chapters=2, planned=2) / "manuscript/chapters"
        first, second = "chapter-01.md", "chapter-02.md"
        before = {p.name: p.read_bytes() for p in folder.glob("chapter-*.md")}
        st, _ = _req(
            f"{self.base}/api/books/tabs-reorder/chapters/reorder",
            method="POST",
            payload={"order": [second, first]},
        )
        self.assertEqual(200, st)
        reordered = {p.name: p.read_bytes() for p in folder.glob("chapter-*.md")}
        self.assertEqual(before[second], reordered[first])
        code, _ = _req(
            f"{self.base}/api/books/tabs-reorder/chapters/{first}/delete",
            method="POST",
            payload={"expected_sha256": sha256(before[first]).hexdigest()},
        )
        self.assertEqual(409, code)
        self.assertEqual(reordered, {p.name: p.read_bytes() for p in folder.glob("chapter-*.md")})

    def test_edit_of_deleted_chapter_does_not_recreate_it(self) -> None:
        folder = self._seed_book("tabs-delete", chapters=2, planned=2) / "manuscript/chapters"
        second = "chapter-02.md"
        sha = sha256((folder / second).read_bytes()).hexdigest()
        st, _ = _req(
            f"{self.base}/api/books/tabs-delete/chapters/{second}/delete",
            method="POST",
            payload={"expected_sha256": sha},
        )
        self.assertEqual(200, st)
        after_delete = {p.name: p.read_bytes() for p in folder.glob("chapter-*.md")}
        self.assertNotIn(second, after_delete)
        code, _ = _req(
            f"{self.base}/api/books/tabs-delete/chapters/{second}",
            method="POST",
            payload={"content": "Stale tab edit", "expected_sha256": sha},
        )
        self.assertEqual(409, code)
        self.assertEqual(after_delete, {p.name: p.read_bytes() for p in folder.glob("chapter-*.md")})

    def test_persistent_chapter_identity_and_version_guards_across_ops(self) -> None:
        self._seed_book("id-guards", chapters=1, planned=4)
        st, d0 = _req(f"{self.base}/api/books/id-guards")
        self.assertEqual(200, st)
        ch1_meta = d0["chapters"][0]
        ch1_id = ch1_meta["chapter_id"]
        ch1_sha = ch1_meta["sha256"]
        self.assertTrue(ch1_id.startswith("ch-"))

        # Edit once so chapter-01 has a revision snapshot, then duplicate -> identical bytes in ch1 and ch2!
        st, saved = _req(f"{self.base}/api/books/id-guards/chapters/chapter-01.md", method="POST", payload={
            "content": "# Chapter 1\n\nSame text before swap.\n",
            "expected_sha256": ch1_sha,
            "expected_chapter_id": ch1_id,
        })
        self.assertEqual(200, st)
        st, revs = _req(f"{self.base}/api/books/id-guards/revisions?chapter=chapter-01.md")
        self.assertEqual(200, st)
        old_rev_id = revs["revisions"][0]["id"]

        st, dup = _req(f"{self.base}/api/books/id-guards/chapters/chapter-01.md/duplicate", method="POST", payload={
            "expected_sha256": saved["sha256"],
            "expected_chapter_id": ch1_id,
            "expected_list_version": saved["list_version"],
        })
        self.assertEqual(201, st)
        self.assertNotEqual(ch1_id, dup["chapter_id"])
        self.assertEqual(saved["sha256"], dup["sha256"])  # Identical content bytes!

        # Reorder identical-byte chapters: ch2 moves into chapter-01.md slot, ch1 into chapter-02.md slot
        st, reordered = _req(f"{self.base}/api/books/id-guards/chapters/reorder", method="POST", payload={
            "order": ["chapter-02.md", "chapter-01.md"],
            "expected_chapter_ids": [ch1_id, dup["chapter_id"]],
            "expected_list_version": dup["list_version"],
        })
        self.assertEqual(200, st)
        self.assertEqual(dup["chapter_id"], reordered["chapters"][0]["chapter_id"])
        self.assertEqual(ch1_id, reordered["chapters"][1]["chapter_id"])

        # Even with identical SHA256, stale expected_chapter_id rejects delete, duplicate, reorder, edit, and restore
        for url, payload in (
            (f"{self.base}/api/books/id-guards/chapters/chapter-01.md/delete", {
                "expected_chapter_id": ch1_id, "expected_sha256": saved["sha256"], "expected_list_version": dup["list_version"],
            }),
            (f"{self.base}/api/books/id-guards/chapters/chapter-01.md/duplicate", {
                "expected_chapter_id": ch1_id, "expected_sha256": saved["sha256"], "expected_list_version": dup["list_version"],
            }),
            (f"{self.base}/api/books/id-guards/chapters/chapter-01.md", {
                "content": "# Wrong chapter overwritten!\n",
                "expected_chapter_id": ch1_id, "expected_sha256": saved["sha256"],
            }),
            (f"{self.base}/api/books/id-guards/chapters/reorder", {
                "order": ["chapter-02.md", "chapter-01.md"],
                "expected_chapter_ids": [ch1_id, dup["chapter_id"]],
                "expected_list_version": dup["list_version"],
            }),
            (f"{self.base}/api/books/id-guards/restore", {
                "chapter": "chapter-01.md",
                "revision_id": old_rev_id,
                "which": "before",
                "expected_chapter_id": ch1_id,
                "expected_sha256": saved["sha256"],
                "expected_list_version": dup["list_version"],
            }),
        ):
            code, err_body = _req(url, method="POST", payload=payload)
            self.assertEqual(409, code, f"Expected 409 for {url}: {err_body}")
            self.assertEqual(reordered["list_version"], err_body["current_list_version"])

        # Force=True still must never recreate a deleted chapter via edit endpoint
        st, d_after = _req(f"{self.base}/api/books/id-guards")
        ch2_meta = d_after["chapters"][1]
        st, _ = _req(f"{self.base}/api/books/id-guards/chapters/chapter-02.md/delete", method="POST", payload={
            "expected_chapter_id": ch2_meta["chapter_id"],
            "expected_sha256": ch2_meta["sha256"],
            "expected_list_version": d_after["chapters_list_version"],
        })
        self.assertEqual(200, st)
        code, _ = _req(f"{self.base}/api/books/id-guards/chapters/chapter-02.md", method="POST", payload={
            "content": "Cannot resurrect",
            "force": True,
        })
        self.assertEqual(409, code)



if __name__ == "__main__":
    unittest.main()
