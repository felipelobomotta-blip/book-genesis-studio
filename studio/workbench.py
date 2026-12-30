"""Editorial workbench & Story Architecture engine for Book Genesis Studio 6.0.

Provides pure-stdlib helpers for:
- Atomic chapter editing with automatic snapshot backups, unified diffs, and restore
- Isolated selective passage rewrites & Creative Room grounded editorial chat
- Structured extraction for Characters, Timeline/Continuity, Emotional Curve Map,
  Production Telemetry, and Pre-Publication Readiness Checklists
"""
from __future__ import annotations

from datetime import datetime, timezone
import difflib
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import sys
import threading
import time
from typing import Callable
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/book-genesis/scripts"
for _p in (ROOT, SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from launcher.autonomous import controlled_command
from launcher.native import find_native
from run_host_call import HostCallError, run_host_call
from workflow_roles import TEXT, array, obj, validate_json


REWRITE_SCHEMA = obj({
    "rewritten_passage": TEXT,
    "rationale": TEXT,
    "continuity_notes": TEXT,
})

CHAT_SCHEMA = obj({
    "reply": TEXT,
    "referenced_chapters": array(TEXT),
    "action_suggestions": array(TEXT),
})

ALLOWED_MODES = ("autonomous", "collaborative", "authorial")
CHECKPOINT_GATES = ("phase_0_premise", "phase_2_outline", "ch1_opening")

_BOOK_LOCKS_GUARD = threading.Lock()
_BOOK_LOCKS: dict[str, threading.RLock] = {}


def _book_lock(book_dir: Path) -> threading.RLock:
    key = str(book_dir.resolve())
    with _BOOK_LOCKS_GUARD:
        lock = _BOOK_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _BOOK_LOCKS[key] = lock
        return lock


class ConflictError(ValueError):
    """Raised when an edit or chapter mutation collides with a newer on-disk state."""

    def __init__(
        self,
        message: str,
        *,
        current_sha256: str = "",
        current_content: str = "",
        current_chapter_id: str = "",
        current_list_version: str = "",
        current_order: list[dict] | None = None,
    ):
        super().__init__(message)
        self.current_sha256 = current_sha256
        self.current_content = current_content
        self.current_chapter_id = current_chapter_id
        self.current_list_version = current_list_version
        self.current_order = current_order or []


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _read_json(path: Path) -> dict | list | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def _write_bytes_atomic(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid4().hex[:8]}.tmp")
    delays = (0.01, 0.02, 0.04, 0.08, 0.12, 0.20, 0.30)
    try:
        tmp.write_bytes(raw)
        for attempt in range(len(delays) + 1):
            try:
                tmp.replace(path)
                break
            except PermissionError as exc:
                if os.name != "nt" or getattr(exc, "winerror", None) not in (5, 32, 33) or attempt == len(delays):
                    raise
                time.sleep(delays[attempt])
    finally:
        tmp.unlink(missing_ok=True)


def _write_json_atomic(path: Path, payload: object) -> None:
    raw = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    _write_bytes_atomic(path, raw)


def _write_text_atomic(path: Path, text: str) -> None:
    # Always write exact UTF-8 bytes so Windows never rewrites LF to CRLF.
    _write_bytes_atomic(path, text.encode("utf-8"))


def content_sha256(text_or_bytes: str | bytes) -> str:
    raw = text_or_bytes.encode("utf-8") if isinstance(text_or_bytes, str) else text_or_bytes
    return sha256(raw).hexdigest()


def count_prose_words(text: str) -> int:
    lines = text.splitlines()
    if lines and lines[0].lstrip().startswith("#"):
        body = "\n".join(lines[1:])
    else:
        body = text
    return len(re.findall(r"\b[\w'-]+\b", body))


def safe_chapter_path(book_dir: Path, filename: str) -> Path:
    if not re.fullmatch(r"chapter-\d{2,3}\.md", str(filename or "")):
        raise ValueError("Invalid chapter filename")
    root = (book_dir / "manuscript/chapters").resolve()
    target = (root / filename).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ValueError("Invalid chapter path") from exc
    return target


def _history_index_path(book_dir: Path) -> Path:
    return book_dir / ".book-genesis/studio-revisions.json"


def _history_folder(book_dir: Path, chapter_file: str) -> Path:
    return book_dir / ".book-genesis/studio-history" / Path(chapter_file).stem


# The previous bytes at a destination filename can belong to a different
# chapter. Keep these events for the audit trail, never as editable revisions.
_STRUCTURE_EVENTS = frozenset({"author_reorder", "author_delete_reindex", "author_delete"})


def _is_text_revision(row: dict) -> bool:
    return bool(row.get("chapter_id")) and row.get("source") not in _STRUCTURE_EVENTS


def _retain_history(history: list[dict]) -> list[dict]:
    """Renumbering many chapters must not evict the author's text edits."""
    counts = {True: 0, False: 0}
    retained = []
    for row in history:
        structural = row.get("source") in _STRUCTURE_EVENTS
        if counts[structural] < 200:
            retained.append(row)
            counts[structural] += 1
    return retained


def _load_history_index(book_dir: Path) -> list[dict]:
    data = _read_json(_history_index_path(book_dir))
    return data if isinstance(data, list) else []


def _line_diff(before_text: str, after_text: str, *, before_label: str = "before", after_label: str = "after") -> list[dict]:
    sm = difflib.SequenceMatcher(None, before_text.splitlines(), after_text.splitlines())
    rows: list[dict] = []
    a_lines = before_text.splitlines()
    b_lines = after_text.splitlines()
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            slice_lines = a_lines[i1:i2]
            if len(slice_lines) > 6 and rows:
                for line in slice_lines[:2]:
                    rows.append({"op": "context", "text": line})
                rows.append({"op": "skip", "text": f"... {len(slice_lines) - 4} unchanged lines ..."})
                for line in slice_lines[-2:]:
                    rows.append({"op": "context", "text": line})
            else:
                for line in slice_lines[:4]:
                    rows.append({"op": "context", "text": line})
        elif tag in ("replace", "delete"):
            for line in a_lines[i1:i2]:
                rows.append({"op": "remove", "text": line})
            if tag == "replace":
                for line in b_lines[j1:j2]:
                    rows.append({"op": "add", "text": line})
        elif tag == "insert":
            for line in b_lines[j1:j2]:
                rows.append({"op": "add", "text": line})
    return rows[:250]


def _recompute_author_edit_marker(book_dir: Path, chapter_file: str, current_sha: str, *, source: str, note: str) -> None:
    marker_path = book_dir / ".book-genesis/author-edits.json"
    marker = _read_json(marker_path)
    if not isinstance(marker, dict):
        marker = {"edited_chapters": {}}
    edited = marker.setdefault("edited_chapters", {})

    final_meas = _read_json(book_dir / "evaluations/final-measurement.json")
    workflow = _read_json(book_dir / ".book-genesis/workflow.json")
    eval_sha = (final_meas.get("sources") or {}).get(chapter_file) if isinstance(final_meas, dict) else None
    canon_sha = (workflow.get("canonical") or {}).get(f"manuscript/chapters/{chapter_file}") if isinstance(workflow, dict) else None

    if eval_sha and current_sha == eval_sha:
        edited.pop(chapter_file, None)
    elif eval_sha is None and canon_sha and current_sha == canon_sha:
        edited.pop(chapter_file, None)
    elif eval_sha is None and canon_sha is None and source == "restore":
        edited.pop(chapter_file, None)
    else:
        edited[chapter_file] = {
            "updated_at": _now(),
            "sha256": current_sha,
            "source": source,
            "note": note,
        }
    _write_json_atomic(marker_path, marker)


def _manifest_path(book_dir: Path) -> Path:
    return book_dir / ".book-genesis/chapter-manifest.json"


def _compute_list_version(list_seq: int, chapters_map: dict[str, dict]) -> str:
    ordered = [
        (name, str((chapters_map.get(name) or {}).get("chapter_id") or ""))
        for name in sorted(chapters_map, key=lambda n: (_chapter_number(n), n))
    ]
    digest = content_sha256(json.dumps(ordered, separators=(",", ":"), ensure_ascii=False))
    return f"lv-{list_seq}-{digest[:16]}"


def _manifest_order_snapshot(book_dir: Path, manifest: dict) -> list[dict]:
    chapters_map = manifest.get("chapters") or {}
    rows: list[dict] = []
    for path in _sorted_chapters(book_dir):
        raw_bytes = path.read_bytes()
        text = raw_bytes.decode("utf-8", errors="replace")
        first_line = next((ln.lstrip("#").strip() for ln in text.splitlines() if ln.strip()), path.stem)
        meta = chapters_map.get(path.name) or {}
        rows.append({
            "file": path.name,
            "chapter_id": str(meta.get("chapter_id") or ""),
            "title": first_line,
            "sha256": content_sha256(raw_bytes),
        })
    return rows


def ensure_chapter_manifest(book_dir: Path, *, bump_list_seq: bool = False) -> dict:
    """Sync and persist stable per-chapter IDs and structural list_version under the book lock."""
    with _book_lock(book_dir):
        mpath = _manifest_path(book_dir)
        raw = _read_json(mpath)
        existing_map = raw.get("chapters") if isinstance(raw, dict) and isinstance(raw.get("chapters"), dict) else {}
        list_seq = int(raw.get("list_seq") or 0) if isinstance(raw, dict) else 0
        next_map: dict[str, dict] = {}
        structure_changed = raw is None
        sha_changed = False
        for path in _sorted_chapters(book_dir):
            sha = content_sha256(path.read_bytes())
            prev = existing_map.get(path.name)
            if isinstance(prev, dict) and prev.get("chapter_id"):
                cid = str(prev["chapter_id"])
                created_at = str(prev.get("created_at") or _now())
                if str(prev.get("sha256") or "") != sha:
                    sha_changed = True
            else:
                cid = f"ch-{uuid4().hex[:12]}"
                created_at = _now()
                structure_changed = True
            next_map[path.name] = {
                "chapter_id": cid,
                "sha256": sha,
                "created_at": created_at,
            }
        if set(existing_map.keys()) != set(next_map.keys()):
            structure_changed = True
        if bump_list_seq or structure_changed:
            list_seq += 1
        list_version = _compute_list_version(list_seq, next_map)
        prev_lv = str(raw.get("list_version") or "") if isinstance(raw, dict) else ""
        manifest = {
            "version": 1,
            "list_seq": list_seq,
            "list_version": list_version,
            "chapters": next_map,
        }
        if structure_changed or sha_changed or bump_list_seq or prev_lv != list_version:
            _write_json_atomic(mpath, manifest)
        return manifest


def _write_manifest_exact(
    book_dir: Path,
    chapters_map: dict[str, dict],
    *,
    list_seq: int,
) -> dict:
    manifest = {
        "version": 1,
        "list_seq": list_seq,
        "list_version": _compute_list_version(list_seq, chapters_map),
        "chapters": chapters_map,
    }
    _write_json_atomic(_manifest_path(book_dir), manifest)
    return manifest


def _save_chapter_bytes(
    book_dir: Path,
    chapter_file: str,
    after_bytes: bytes,
    *,
    note: str,
    source: str,
    expected_sha256: str | None = None,
    expected_chapter_id: str | None = None,
    expected_list_version: str | None = None,
    force: bool = False,
    allow_create: bool = True,
    chapter_id: str | None = None,
) -> dict:
    """Atomically write exact UTF-8 chapter bytes after optional conflict check and snapshot."""
    target = safe_chapter_path(book_dir, chapter_file)
    try:
        after_text = after_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("Chapter content must be valid UTF-8 text.") from exc
    if not after_text.strip():
        raise ValueError("Chapter content cannot be empty.")

    with _book_lock(book_dir):
        manifest = ensure_chapter_manifest(book_dir)
        chapters_map = dict(manifest.get("chapters") or {})
        exists = target.is_file()
        before_bytes = target.read_bytes() if exists else b""
        before_sha = content_sha256(before_bytes) if before_bytes else ""
        before_text = before_bytes.decode("utf-8", errors="replace") if before_bytes else ""
        current_entry = chapters_map.get(chapter_file) or {}
        current_id = str(current_entry.get("chapter_id") or "")
        current_lv = str(manifest.get("list_version") or "")
        current_order = _manifest_order_snapshot(book_dir, manifest)

        if not exists and not allow_create:
            raise ConflictError(
                f"CONFLICT: {chapter_file} was deleted or moved elsewhere; save aborted without recreating it.",
                current_sha256="",
                current_content="",
                current_chapter_id="",
                current_list_version=current_lv,
                current_order=current_order,
            )

        # Overwrite confirms the specific disk version presented in a 409.
        # It must never disable the identity, order or content checks.
        conflict = None
        if force and not (expected_chapter_id and expected_list_version and expected_sha256):
            conflict = "Overwrite requires the chapter ID, list version and disk SHA from the conflict."
        elif expected_list_version is not None and current_lv != expected_list_version:
            conflict = f"Chapter list changed before saving {chapter_file}."
        elif expected_chapter_id is not None and current_id != expected_chapter_id:
            conflict = f"{chapter_file} now holds a different chapter."
        elif expected_sha256 is not None and before_sha != expected_sha256:
            conflict = f"{chapter_file} was modified elsewhere since you opened it."
        if conflict:
            raise ConflictError(
                f"CONFLICT: {conflict}",
                current_sha256=before_sha,
                current_content=before_text,
                current_chapter_id=current_id,
                current_list_version=current_lv,
                current_order=current_order,
            )

        target_id = chapter_id or current_id or f"ch-{uuid4().hex[:12]}"
        after_sha = content_sha256(after_bytes)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        rev_id = f"rev-{stamp}-{uuid4().hex[:6]}"

        hist_dir = _history_folder(book_dir, chapter_file)
        hist_dir.mkdir(parents=True, exist_ok=True)
        before_rel = ""
        if before_bytes:
            before_snap = hist_dir / f"{rev_id}-before.md"
            _write_bytes_atomic(before_snap, before_bytes)
            before_rel = before_snap.relative_to(book_dir).as_posix()

        after_snap = hist_dir / f"{rev_id}-after.md"
        _write_bytes_atomic(after_snap, after_bytes)
        after_rel = after_snap.relative_to(book_dir).as_posix()

        _write_bytes_atomic(target, after_bytes)
        _recompute_author_edit_marker(book_dir, chapter_file, after_sha, source=source, note=note)

        next_seq = int(manifest.get("list_seq") or 0) + (1 if not exists else 0)
        chapters_map[chapter_file] = {
            "chapter_id": target_id,
            "sha256": after_sha,
            "created_at": str(current_entry.get("created_at") or _now()) if exists and not chapter_id else _now(),
        }
        updated_manifest = _write_manifest_exact(book_dir, chapters_map, list_seq=next_seq)

        entry = {
            "id": rev_id,
            "chapter": chapter_file,
            "chapter_id": target_id,
            "timestamp": _now(),
            "source": source,
            "note": str(note or "").strip()[:240],
            "before_sha256": before_sha,
            "after_sha256": after_sha,
            "before_words": count_prose_words(before_text) if before_bytes else 0,
            "after_words": count_prose_words(after_text),
            "before_file": before_rel,
            "after_file": after_rel,
        }
        history = _load_history_index(book_dir)
        history.insert(0, entry)
        _write_json_atomic(_history_index_path(book_dir), _retain_history(history))

        return {
            "ok": True,
            "file": chapter_file,
            "chapter_id": target_id,
            "list_version": updated_manifest["list_version"],
            "revision": entry,
            "sha256": after_sha,
            "words": entry["after_words"],
            "diff": _line_diff(before_text, after_text),
        }


def save_chapter_edit(
    book_dir: Path,
    chapter_file: str,
    new_content: str,
    *,
    note: str = "Manual edit in Studio Workbench",
    source: str = "author_edit",
    expected_sha256: str | None = None,
    expected_chapter_id: str | None = None,
    expected_list_version: str | None = None,
    force: bool = False,
) -> dict:
    """Save edits to an existing chapter in canonical UTF-8 LF format; never recreates deleted files."""
    normalized = str(new_content or "").replace("\r\n", "\n")
    return _save_chapter_bytes(
        book_dir,
        chapter_file,
        normalized.encode("utf-8"),
        note=note,
        source=source,
        expected_sha256=expected_sha256,
        expected_chapter_id=expected_chapter_id,
        expected_list_version=expected_list_version,
        force=force,
        allow_create=False,
    )


def _chapter_number(filename: str) -> int:
    match = re.fullmatch(r"chapter-(\d{2,3})\.md", filename)
    return int(match.group(1)) if match else 0


def _sorted_chapters(book_dir: Path) -> list[Path]:
    chapters_dir = book_dir / "manuscript/chapters"
    if not chapters_dir.is_dir():
        return []
    return sorted(chapters_dir.glob("chapter-*.md"), key=lambda p: (_chapter_number(p.name), p.name))


def create_chapter(
    book_dir: Path,
    *,
    title: str = "",
    content: str = "",
    expected_chapter_count: int | None = None,
    expected_list_version: str | None = None,
) -> dict:
    """Create the next sequential chapter file atomically in manuscript/chapters/."""
    with _book_lock(book_dir):
        manifest = ensure_chapter_manifest(book_dir)
        existing = _sorted_chapters(book_dir)
        current_lv = str(manifest.get("list_version") or "")
        if expected_list_version is not None and current_lv != expected_list_version:
            latest = existing[-1] if existing else None
            raise ConflictError(
                "CONFLICT: Chapter list changed before creating chapter.",
                current_sha256=content_sha256(latest.read_bytes()) if latest else "",
                current_content=_read_text(latest) if latest else "",
                current_list_version=current_lv,
                current_order=_manifest_order_snapshot(book_dir, manifest),
            )
        if expected_chapter_count is not None and len(existing) != expected_chapter_count:
            latest = existing[-1] if existing else None
            raise ConflictError(
                "CONFLICT: Chapter list changed before creating chapter.",
                current_sha256=content_sha256(latest.read_bytes()) if latest else "",
                current_content=_read_text(latest) if latest else "",
                current_list_version=current_lv,
                current_order=_manifest_order_snapshot(book_dir, manifest),
            )
        next_num = (_chapter_number(existing[-1].name) + 1) if existing else 1
        filename = f"chapter-{next_num:02d}.md"
        clean_title = str(title or "").strip() or f"Chapter {next_num}"
        clean_body = str(content or "").replace("\r\n", "\n")
        if clean_body.strip():
            first_non_empty = next((ln.strip() for ln in clean_body.splitlines() if ln.strip()), "")
            text = clean_body if first_non_empty.startswith("#") else f"# {clean_title}\n\n{clean_body.lstrip()}"
        else:
            text = f"# {clean_title}\n\n"
        if not text.endswith("\n"):
            text += "\n"
        return _save_chapter_bytes(
            book_dir,
            filename,
            text.encode("utf-8"),
            note=f"Created {filename}",
            source="author_create",
            allow_create=True,
            chapter_id=f"ch-{uuid4().hex[:12]}",
        )


def duplicate_chapter(
    book_dir: Path,
    chapter_file: str,
    *,
    expected_sha256: str | None = None,
    expected_chapter_id: str | None = None,
    expected_list_version: str | None = None,
) -> dict:
    """Duplicate an existing chapter into the next sequential slot with version/identity verification."""
    with _book_lock(book_dir):
        manifest = ensure_chapter_manifest(book_dir)
        chapters_map = dict(manifest.get("chapters") or {})
        current_lv = str(manifest.get("list_version") or "")
        current_order = _manifest_order_snapshot(book_dir, manifest)

        if expected_list_version is not None and current_lv != expected_list_version:
            raise ConflictError(
                f"CONFLICT: Chapter list changed before duplicating {chapter_file}.",
                current_list_version=current_lv,
                current_order=current_order,
            )

        src = safe_chapter_path(book_dir, chapter_file)
        if not src.is_file():
            if expected_sha256 is not None or expected_chapter_id is not None or expected_list_version is not None:
                raise ConflictError(
                    f"CONFLICT: {chapter_file} was deleted or moved before duplicating.",
                    current_list_version=current_lv,
                    current_order=current_order,
                )
            raise FileNotFoundError(f"Chapter {chapter_file} not found")

        raw = src.read_bytes()
        src_sha = content_sha256(raw)
        src_text = raw.decode("utf-8", errors="replace")
        src_id = str((chapters_map.get(chapter_file) or {}).get("chapter_id") or "")

        if expected_chapter_id is not None and src_id != expected_chapter_id:
            raise ConflictError(
                f"CONFLICT: {chapter_file} now holds a different chapter.",
                current_sha256=src_sha,
                current_content=src_text,
                current_chapter_id=src_id,
                current_list_version=current_lv,
                current_order=current_order,
            )
        if expected_sha256 is not None and src_sha != expected_sha256:
            raise ConflictError(
                f"CONFLICT: {chapter_file} changed elsewhere before duplicating.",
                current_sha256=src_sha,
                current_content=src_text,
                current_chapter_id=src_id,
                current_list_version=current_lv,
                current_order=current_order,
            )

        existing = _sorted_chapters(book_dir)
        next_num = (_chapter_number(existing[-1].name) + 1) if existing else 1
        new_name = f"chapter-{next_num:02d}.md"
        return _save_chapter_bytes(
            book_dir,
            new_name,
            raw,
            note=f"Duplicated from {chapter_file}",
            source="author_duplicate",
            allow_create=True,
            chapter_id=f"ch-{uuid4().hex[:12]}",
        )


def delete_chapter(
    book_dir: Path,
    chapter_file: str,
    *,
    expected_sha256: str | None = None,
    expected_chapter_id: str | None = None,
    expected_list_version: str | None = None,
) -> dict:
    """Archive a snapshot of a verified chapter, delete it, and reindex remaining chapters keeping IDs."""
    with _book_lock(book_dir):
        manifest = ensure_chapter_manifest(book_dir)
        chapters_map = dict(manifest.get("chapters") or {})
        current_lv = str(manifest.get("list_version") or "")
        current_order = _manifest_order_snapshot(book_dir, manifest)

        if expected_list_version is not None and current_lv != expected_list_version:
            raise ConflictError(
                f"CONFLICT: Chapter list changed before deleting {chapter_file}.",
                current_list_version=current_lv,
                current_order=current_order,
            )

        target = safe_chapter_path(book_dir, chapter_file)
        if not target.is_file():
            if expected_sha256 is not None or expected_chapter_id is not None or expected_list_version is not None:
                raise ConflictError(
                    f"CONFLICT: {chapter_file} was already deleted or moved.",
                    current_list_version=current_lv,
                    current_order=current_order,
                )
            raise FileNotFoundError(f"Chapter {chapter_file} not found")

        before_bytes = target.read_bytes()
        before_sha = content_sha256(before_bytes)
        before_text = before_bytes.decode("utf-8", errors="replace")
        target_meta = chapters_map.get(chapter_file) or {}
        target_id = str(target_meta.get("chapter_id") or "")

        if expected_chapter_id is not None and target_id != expected_chapter_id:
            raise ConflictError(
                f"CONFLICT: {chapter_file} now holds a different chapter and was not deleted.",
                current_sha256=before_sha,
                current_content=before_text,
                current_chapter_id=target_id,
                current_list_version=current_lv,
                current_order=current_order,
            )
        if expected_sha256 is not None and before_sha != expected_sha256:
            raise ConflictError(
                f"CONFLICT: {chapter_file} changed or moved elsewhere before deleting.",
                current_sha256=before_sha,
                current_content=before_text,
                current_chapter_id=target_id,
                current_list_version=current_lv,
                current_order=current_order,
            )

        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        rev_id = f"rev-{stamp}-{uuid4().hex[:6]}"
        hist_dir = _history_folder(book_dir, chapter_file)
        hist_dir.mkdir(parents=True, exist_ok=True)
        snap_path = hist_dir / f"{rev_id}-deleted.md"
        _write_bytes_atomic(snap_path, before_bytes)

        remaining: list[tuple[str, str, str, bytes]] = []
        for p in _sorted_chapters(book_dir):
            if p.name == chapter_file:
                continue
            rmeta = chapters_map.get(p.name) or {}
            remaining.append((
                p.name,
                str(rmeta.get("chapter_id") or f"ch-{uuid4().hex[:12]}"),
                str(rmeta.get("created_at") or _now()),
                p.read_bytes(),
            ))

        new_chapters_map: dict[str, dict] = {}
        for idx, (orig_name, cid, created_at, raw) in enumerate(remaining, start=1):
            dest_name = f"chapter-{idx:02d}.md"
            if orig_name != dest_name:
                _save_chapter_bytes(
                    book_dir,
                    dest_name,
                    raw,
                    note=f"Reindexed from {orig_name} after deleting {chapter_file}",
                    source="author_delete_reindex",
                    allow_create=True,
                    chapter_id=cid,
                )
            new_chapters_map[dest_name] = {
                "chapter_id": cid,
                "sha256": content_sha256(raw),
                "created_at": created_at,
            }
        for leftover in _sorted_chapters(book_dir):
            if _chapter_number(leftover.name) > len(remaining):
                leftover.unlink(missing_ok=True)
        if not remaining:
            target.unlink(missing_ok=True)

        marker_path = book_dir / ".book-genesis/author-edits.json"
        marker = _read_json(marker_path)
        if isinstance(marker, dict) and isinstance(marker.get("edited_chapters"), dict):
            cleaned_edits = {k: v for k, v in marker["edited_chapters"].items() if k in new_chapters_map}
            if cleaned_edits != marker["edited_chapters"]:
                marker["edited_chapters"] = cleaned_edits
                _write_json_atomic(marker_path, marker)

        updated_manifest = _write_manifest_exact(
            book_dir,
            new_chapters_map,
            list_seq=int(manifest.get("list_seq") or 0) + 1,
        )

        history = _load_history_index(book_dir)
        history.insert(0, {
            "id": rev_id,
            "chapter": chapter_file,
            "chapter_id": target_id,
            "timestamp": _now(),
            "source": "author_delete",
            "note": f"Deleted {chapter_file} (archived snapshot)",
            "before_sha256": before_sha,
            "after_sha256": "",
            "before_words": count_prose_words(before_text),
            "after_words": 0,
            "before_file": snap_path.relative_to(book_dir).as_posix(),
            "after_file": "",
        })
        _write_json_atomic(_history_index_path(book_dir), _retain_history(history))
        return {
            "ok": True,
            "deleted": chapter_file,
            "deleted_chapter_id": target_id,
            "remaining_count": len(remaining),
            "list_version": updated_manifest["list_version"],
            "order": list(new_chapters_map.keys()),
        }


def reorder_chapters(
    book_dir: Path,
    ordered_files: list[str] | None = None,
    *,
    ordered_ids: list[str] | None = None,
    expected_chapter_ids: list[str] | None = None,
    expected_list_version: str | None = None,
) -> dict:
    """Reorder existing chapters sequentially, checking list version and preserving chapter IDs."""
    with _book_lock(book_dir):
        manifest = ensure_chapter_manifest(book_dir)
        chapters_map = dict(manifest.get("chapters") or {})
        current = _sorted_chapters(book_dir)
        current_names = [p.name for p in current]
        current_ids = [str((chapters_map.get(name) or {}).get("chapter_id") or "") for name in current_names]
        current_lv = str(manifest.get("list_version") or "")
        current_order = _manifest_order_snapshot(book_dir, manifest)

        if expected_list_version is not None and current_lv != expected_list_version:
            raise ConflictError(
                "CONFLICT: Chapter list changed elsewhere before reordering.",
                current_list_version=current_lv,
                current_order=current_order,
            )
        if expected_chapter_ids is not None and list(expected_chapter_ids) != current_ids:
            raise ConflictError(
                "CONFLICT: Chapter identity order changed elsewhere before reordering.",
                current_list_version=current_lv,
                current_order=current_order,
            )

        if ordered_ids is not None:
            requested_ids = [str(cid) for cid in ordered_ids]
            if len(requested_ids) != len(current_ids) or sorted(requested_ids) != sorted(current_ids):
                raise ConflictError(
                    "CONFLICT: Chapter list changed elsewhere before reordering.",
                    current_list_version=current_lv,
                    current_order=current_order,
                )
            id_to_file = {str((chapters_map.get(name) or {}).get("chapter_id") or ""): name for name in current_names}
            resolved_files = [id_to_file[cid] for cid in requested_ids]
        else:
            resolved_files = [str(x) for x in (ordered_files or [])]
            if sorted(resolved_files) != sorted(current_names) or len(resolved_files) != len(current_names):
                raise ValueError("ordered_files must match existing chapters exactly.")

        payloads: list[tuple[str, str, str, bytes]] = []
        for name in resolved_files:
            meta = chapters_map.get(name) or {}
            payloads.append((
                name,
                str(meta.get("chapter_id") or f"ch-{uuid4().hex[:12]}"),
                str(meta.get("created_at") or _now()),
                safe_chapter_path(book_dir, name).read_bytes(),
            ))

        new_chapters_map: dict[str, dict] = {}
        for idx, (src_name, cid, created_at, raw) in enumerate(payloads, start=1):
            dest_name = f"chapter-{idx:02d}.md"
            dest_path = book_dir / "manuscript/chapters" / dest_name
            if not dest_path.is_file() or dest_path.read_bytes() != raw:
                _save_chapter_bytes(
                    book_dir,
                    dest_name,
                    raw,
                    note=f"Reordered from {src_name} to {dest_name}",
                    source="author_reorder",
                    allow_create=True,
                    chapter_id=cid,
                )
            new_chapters_map[dest_name] = {
                "chapter_id": cid,
                "sha256": content_sha256(raw),
                "created_at": created_at,
            }

        updated_manifest = _write_manifest_exact(
            book_dir,
            new_chapters_map,
            list_seq=int(manifest.get("list_seq") or 0) + 1,
        )
        return {
            "ok": True,
            "order": [f"chapter-{i:02d}.md" for i in range(1, len(payloads) + 1)],
            "chapters": _manifest_order_snapshot(book_dir, updated_manifest),
            "list_version": updated_manifest["list_version"],
        }


def list_revisions(book_dir: Path, chapter_file: str | None = None) -> list[dict]:
    # Resolve filenames and revisions from one consistent state. Snapshot
    # files are immutable, so rendering the diffs need not hold the lock.
    with _book_lock(book_dir):
        manifest = ensure_chapter_manifest(book_dir)
        files = {meta["chapter_id"]: name for name, meta in manifest["chapters"].items()}
        history = _load_history_index(book_dir)
    out: list[dict] = []
    for item in history:
        if not isinstance(item, dict) or not _is_text_revision(item):
            continue
        current_file = files.get(item["chapter_id"])
        if not current_file or (chapter_file and current_file != chapter_file):
            continue
        row = dict(item, chapter=current_file)
        before_path = book_dir / str(item.get("before_file") or "")
        after_path = book_dir / str(item.get("after_file") or "")
        before_text = _read_text(before_path) if item.get("before_file") and before_path.is_file() else ""
        after_text = _read_text(after_path) if item.get("after_file") and after_path.is_file() else ""
        row["can_restore_before"] = bool(before_text)
        row["can_restore_after"] = bool(after_text)
        row["diff"] = _line_diff(before_text, after_text) if (before_text or after_text) else []
        out.append(row)
        if len(out) >= 60:
            break
    return out


def restore_revision(
    book_dir: Path,
    chapter_file: str,
    revision_id: str,
    *,
    which: str = "before",
    expected_sha256: str | None = None,
    expected_chapter_id: str | None = None,
    expected_list_version: str | None = None,
) -> dict:
    with _book_lock(book_dir):
        manifest = ensure_chapter_manifest(book_dir)
        chapters_map = dict(manifest.get("chapters") or {})
        current_lv = str(manifest.get("list_version") or "")
        current_order = _manifest_order_snapshot(book_dir, manifest)

        if expected_list_version is not None and current_lv != expected_list_version:
            raise ConflictError(
                f"CONFLICT: Chapter list changed before restoring {chapter_file}.",
                current_list_version=current_lv,
                current_order=current_order,
            )

        target = safe_chapter_path(book_dir, chapter_file)
        if not target.is_file():
            raise ConflictError(
                f"CONFLICT: {chapter_file} was deleted or moved; cannot restore onto missing chapter.",
                current_list_version=current_lv,
                current_order=current_order,
            )

        cur_bytes = target.read_bytes()
        cur_sha = content_sha256(cur_bytes)
        cur_text = cur_bytes.decode("utf-8", errors="replace")
        cur_id = str((chapters_map.get(chapter_file) or {}).get("chapter_id") or "")

        if expected_chapter_id is not None and cur_id != expected_chapter_id:
            raise ConflictError(
                f"CONFLICT: {chapter_file} now holds a different chapter and cannot restore this snapshot.",
                current_sha256=cur_sha,
                current_content=cur_text,
                current_chapter_id=cur_id,
                current_list_version=current_lv,
                current_order=current_order,
            )
        if expected_sha256 is not None and cur_sha != expected_sha256:
            raise ConflictError(
                f"CONFLICT: {chapter_file} changed elsewhere before restoring snapshot.",
                current_sha256=cur_sha,
                current_content=cur_text,
                current_chapter_id=cur_id,
                current_list_version=current_lv,
                current_order=current_order,
            )

        history = _load_history_index(book_dir)
        match = next((row for row in history if row.get("id") == revision_id), None)
        if match is None:
            raise ValueError("Revision snapshot not found.")
        if which not in ("before", "after"):
            raise ValueError("Invalid revision side.")
        if not _is_text_revision(match):
            raise ValueError("This event has no verifiable text revision for this chapter.")
        if match["chapter_id"] != cur_id:
            raise ConflictError(
                f"CONFLICT: Revision {revision_id} belongs to another chapter identity after reorder.",
                current_sha256=cur_sha,
                current_content=cur_text,
                current_chapter_id=cur_id,
                current_list_version=current_lv,
                current_order=current_order,
            )
        rel = match.get("before_file") if which == "before" else match.get("after_file")
        if not rel:
            raise ValueError(f"Revision {revision_id} has no {which} snapshot.")
        snap_path = (book_dir / str(rel)).resolve()
        try:
            snap_path.relative_to((book_dir / ".book-genesis/studio-history").resolve())
        except ValueError as exc:
            raise ValueError("Invalid snapshot path") from exc
        if not snap_path.is_file():
            raise ValueError("Snapshot file is missing on disk.")
        restored_bytes = snap_path.read_bytes()
        if content_sha256(restored_bytes) != match.get(f"{which}_sha256"):
            raise ValueError("Snapshot does not match the recorded revision.")
        return _save_chapter_bytes(
            book_dir,
            chapter_file,
            restored_bytes,
            note=f"Restored {which} snapshot from {revision_id}",
            source="restore",
            allow_create=False,
            chapter_id=cur_id,
        )


def prepare_author_repair_cycle(book_dir: Path) -> dict:
    """Transition a finished/stale workflow to Phase 5 after verified Studio chapter edits.

    Archives prior delivery/final artifacts, verifies current chapters match recorded
    Studio revisions (never blessing arbitrary external tampering), and resets Phase 5..7
    so the official runner re-measures, re-scores, re-packages, and re-verifies the EPUB.
    """
    with _book_lock(book_dir):
        wf_path = book_dir / ".book-genesis/workflow.json"
        workflow = _read_json(wf_path)
        if not isinstance(workflow, dict) or not workflow.get("canonical"):
            raise ValueError("Workflow journal is missing canonical baseline.")

        chapters = _sorted_chapters(book_dir)
        if not chapters:
            raise ValueError("Cannot run repair cycle with zero chapters.")
        current_canonical = {
            f"manuscript/chapters/{p.name}": content_sha256(p.read_bytes())
            for p in chapters
        }
        history = _load_history_index(book_dir)
        marker = _read_json(book_dir / ".book-genesis/author-edits.json") or {}
        edited_map = marker.get("edited_chapters") if isinstance(marker, dict) else {}

        # Require every changed chapter relative to workflow['canonical'] to correspond to a recorded Studio revision.
        old_canonical = workflow.get("canonical") or {}
        for rel, current_sha in current_canonical.items():
            if old_canonical.get(rel) != current_sha:
                fname = Path(rel).name
                recorded_shas = {row.get("after_sha256") for row in history if row.get("chapter") == fname}
                if isinstance(edited_map, dict) and isinstance(edited_map.get(fname), dict):
                    recorded_shas.add(edited_map[fname].get("sha256"))
                if current_sha not in recorded_shas:
                    raise ValueError(
                        f"External unrecorded change detected in {rel}; refusing automatic repair transition."
                    )

        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        archive_dir = book_dir / ".book-genesis/studio-history/archived-releases" / f"repair-{stamp}"
        archived: list[str] = []
        stale_paths = [
            book_dir / "evaluations/final-measurement.json",
            book_dir / "evaluations/final-reader-index.json",
            book_dir / "evaluations/delivery-verification.json",
            book_dir / "evaluations/revision-loop.md",
            book_dir / "evaluations/revision-plan.md",
            book_dir / "evaluations/proofread.md",
            book_dir / "artifacts/11-genesis-score.md",
            book_dir / "artifacts/12-editorial-package.md",
            book_dir / "artifacts/13-positioning.md",
        ]
        delivery_dir = book_dir / "delivery"
        if delivery_dir.is_dir():
            stale_paths.extend(p for p in delivery_dir.iterdir() if p.is_file())
        for src in stale_paths:
            if src.is_file():
                rel = src.relative_to(book_dir)
                dest = archive_dir / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dest))
                archived.append(rel.as_posix())

        existing_measures = [
            int(m.group(1))
            for p in (book_dir / "evaluations").glob("measure-*.json")
            if (m := re.fullmatch(r"measure-(\d+)\.json", p.name))
        ]
        next_measure = max(existing_measures + [99]) + 1
        repairs = workflow.setdefault("author_repairs", [])
        repair_seq = len(repairs) + 1
        repairs.append({
            "seq": repair_seq,
            "prepared_at": _now(),
            "measure_number": next_measure,
            "previous_canonical": old_canonical,
            "new_canonical": current_canonical,
            "archived_files": archived,
        })

        for phase_key in ("5", "6", "7"):
            (workflow.get("phase_evidence") or {}).pop(phase_key, None)
        workflow["canonical"] = current_canonical
        workflow["phase"] = 5
        workflow["status"] = "running"
        workflow["pending_mutation"] = None
        workflow["error"] = None
        workflow["author_measure_number"] = next_measure
        workflow["author_repair_seq"] = repair_seq
        workflow.pop("finished_at", None)
        _write_json_atomic(wf_path, workflow)

        marker_path = book_dir / ".book-genesis/author-edits.json"
        _write_json_atomic(marker_path, {"edited_chapters": {}, "repair_in_progress": repair_seq})
        return {"ok": True, "repair_seq": repair_seq, "measure_number": next_measure, "archived": archived}


def _inject_output_schema(command: dict, schema_path: Path, timeout_seconds: int = 180) -> str:
    argv = list(command["argv"])
    if argv[-3:] != ["-o", "{output}", "-"]:
        raise ValueError("Unexpected headless native command layout")
    argv[-3:-3] = ["--output-schema", str(schema_path)]
    return json.dumps({"argv": argv, "timeout_seconds": timeout_seconds})


def _run_isolated_ai_call(
    book_dir: Path,
    *,
    prefix: str,
    packet_text: str,
    schema: dict,
    host: str,
    model: str | None = None,
    effort: str = "medium",
    default_models: dict[str, str] | None = None,
    transport: Callable[[str, dict], dict] | None = None,
) -> dict:
    models = default_models or {"codex": "gpt-5.6-luna", "claude": "claude-sonnet-4-6"}
    clean_host = str(host or "codex").strip().lower()
    if clean_host not in {"codex", "claude"}:
        clean_host = "codex"
    chosen_model = str(model or models[clean_host]).strip()
    chosen_effort = effort if effort in {"low", "medium", "high"} else "medium"

    if transport is not None:
        raw = transport(packet_text, schema)
        scratch = book_dir / ".book-genesis/studio-ai" / f"{prefix}-{uuid4().hex[:8]}"
        scratch.mkdir(parents=True, exist_ok=True)
        resp_path = scratch / "response.json"
        resp_path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
        check = validate_json(resp_path, schema)
        if not check["valid"]:
            raise ValueError("AI response failed schema validation: " + "; ".join(check["errors"]))
        return json.loads(resp_path.read_text(encoding="utf-8-sig"))

    scratch = (book_dir / ".book-genesis/studio-ai" / f"{prefix}-{uuid4().hex[:10]}").resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    schema_path = scratch / "schema.json"
    packet_path = scratch / "packet.md"
    schema_path.write_text(json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8")
    packet_path.write_text(packet_text, encoding="utf-8")

    bridge = ROOT / "skills/book-genesis/scripts/native_claude.py" if clean_host == "claude" else None
    cmd = controlled_command(find_native(clean_host), model=chosen_model, effort=chosen_effort, host=clean_host, bridge=bridge)
    cmd_json = _inject_output_schema(cmd, schema_path, timeout_seconds=180)
    call_id = f"{prefix}-{uuid4().hex[:8]}"
    try:
        receipt = run_host_call(scratch, call_id, packet_path, cmd_json)
    except HostCallError as exc:
        raise RuntimeError(f"AI workbench call failed ({clean_host}): {exc}") from exc

    response_path = scratch / receipt["paths"]["response"]
    check = validate_json(response_path, schema)
    if not check["valid"]:
        raise RuntimeError("AI response failed JSON schema validation: " + "; ".join(check["errors"]))
    return json.loads(response_path.read_text(encoding="utf-8-sig"))


def rewrite_passage(
    book_dir: Path,
    *,
    chapter_file: str,
    selected_text: str,
    instruction: str,
    host: str = "codex",
    model: str | None = None,
    effort: str = "medium",
    default_models: dict[str, str] | None = None,
    transport: Callable[[str, dict], dict] | None = None,
) -> dict:
    """Propose a targeted prose rewrite without modifying canonical manuscript files."""
    chapter_path = safe_chapter_path(book_dir, chapter_file)
    if not chapter_path.is_file():
        raise FileNotFoundError(f"Chapter {chapter_file} not found")
    clean_selection = str(selected_text or "").strip()
    clean_instruction = str(instruction or "").strip()
    if not clean_selection:
        raise ValueError("Select a passage to rewrite.")
    if not clean_instruction:
        raise ValueError("Provide a clear rewrite instruction.")

    config = _read_json(book_dir / ".book-genesis/project.json") or {}
    language = str(config.get("language") or "English")
    chapter_text = chapter_path.read_text(encoding="utf-8")
    voice_text = _read_text(book_dir / "artifacts/05-voice.md")[:2500]
    canon_text = _read_text(book_dir / "artifacts/09-continuity-ledger.md")[:2500]

    packet = (
        "You are a developmental fiction line-editor helping an author rewrite ONE specific passage.\n"
        f"Write the replacement strictly in {language}. Match the established voice and canon facts. "
        "Do NOT alter surrounding plot events or invent unrelated canon.\n\n"
        + json.dumps({
            "chapter": chapter_file,
            "instruction": clean_instruction,
            "selected_passage": clean_selection,
            "chapter_excerpt": chapter_text[:7000],
            "voice_reference": voice_text,
            "continuity_reference": canon_text,
        }, ensure_ascii=False)
    )
    result = _run_isolated_ai_call(
        book_dir,
        prefix="rewrite",
        packet_text=packet,
        schema=REWRITE_SCHEMA,
        host=host,
        model=model,
        effort=effort,
        default_models=default_models,
        transport=transport,
    )
    rewritten = str(result.get("rewritten_passage") or "").strip()
    return {
        "chapter": chapter_file,
        "original_passage": clean_selection,
        "rewritten_passage": rewritten,
        "rationale": str(result.get("rationale") or ""),
        "continuity_notes": str(result.get("continuity_notes") or ""),
        "diff": _line_diff(clean_selection, rewritten),
    }


def load_chat_history(book_dir: Path) -> list[dict]:
    data = _read_json(book_dir / ".book-genesis/studio-chat.json")
    return data if isinstance(data, list) else []


def creative_room_chat(
    book_dir: Path,
    *,
    message: str,
    host: str = "codex",
    model: str | None = None,
    effort: str = "medium",
    default_models: dict[str, str] | None = None,
    transport: Callable[[str, dict], dict] | None = None,
) -> dict:
    """Grounded Creative Room conversation with project artifacts; never modifies canon."""
    clean_msg = str(message or "").strip()
    if not clean_msg:
        raise ValueError("Enter a question or editorial note.")

    config = _read_json(book_dir / ".book-genesis/project.json") or {}
    language = str(config.get("language") or "English")
    history = load_chat_history(book_dir)
    chapters = sorted((book_dir / "manuscript/chapters").glob("chapter-*.md")) if (book_dir / "manuscript/chapters").is_dir() else []

    context = {
        "title": config.get("title") or book_dir.name,
        "language": language,
        "idea": config.get("idea") or "",
        "brief": _read_text(book_dir / "artifacts/00-brief.md")[:2500],
        "characters": _read_text(book_dir / "artifacts/03-characters.md")[:3500],
        "outline": _read_text(book_dir / "artifacts/07-outline.md")[:3500],
        "continuity": _read_text(book_dir / "artifacts/09-continuity-ledger.md")[:2500],
        "saved_chapters": [{"file": p.name, "words": count_prose_words(_read_text(p))} for p in chapters],
        "recent_chat": history[-8:],
        "author_message": clean_msg,
    }
    packet = (
        "You are an editorial story partner in the Creative Room of Book Genesis Studio. "
        f"Respond cleanly in {language}. Ground every suggestion in the supplied artifacts and chapters; "
        "be explicit about trade-offs and cite chapter files when relevant. Return JSON only.\n\n"
        + json.dumps(context, ensure_ascii=False)
    )
    ai = _run_isolated_ai_call(
        book_dir,
        prefix="chat",
        packet_text=packet,
        schema=CHAT_SCHEMA,
        host=host,
        model=model,
        effort=effort,
        default_models=default_models,
        transport=transport,
    )
    assistant_entry = {
        "id": uuid4().hex[:8],
        "role": "editor",
        "text": str(ai.get("reply") or ""),
        "referenced_chapters": list(ai.get("referenced_chapters") or []),
        "action_suggestions": list(ai.get("action_suggestions") or []),
        "at": _now(),
    }
    with _book_lock(book_dir):
        latest_history = load_chat_history(book_dir)
        latest_history.append({"id": uuid4().hex[:8], "role": "author", "text": clean_msg, "at": _now()})
        latest_history.append(assistant_entry)
        _write_json_atomic(book_dir / ".book-genesis/studio-chat.json", latest_history[-100:])
        return {"messages": latest_history[-100:], "latest": assistant_entry}


def parse_characters(book_dir: Path) -> dict:
    """Extract structured character cards and relationships from 03-characters.md / canon."""
    raw = _read_text(book_dir / "artifacts/03-characters.md")
    cards: list[dict] = []
    if raw:
        sections = re.split(r"(?m)^##+\s+", raw)
        for block in sections[1:]:
            lines = [line.strip() for line in block.splitlines() if line.strip()]
            if not lines:
                continue
            heading = re.sub(r"[*_`#]", "", lines[0]).strip()
            lowered = heading.lower()
            if any(skip in lowered for skip in ("differentiation", "matrix", "benchmark", "voice card", "ensemble notes")):
                continue
            fields: dict[str, str] = {}
            summary_lines: list[str] = []
            for line in lines[1:]:
                m = re.match(r"^[-*]?\s*\**([^:*]{2,36})\**\s*:\s*(.+)$", line)
                if m:
                    k = m.group(1).strip().lower()
                    fields[k] = m.group(2).strip()
                else:
                    summary_lines.append(line)
            cards.append({
                "name": heading,
                "role": fields.get("role") or fields.get("papel") or fields.get("archetype") or "",
                "arc": fields.get("arc") or fields.get("arco") or fields.get("want") or fields.get("desire") or "",
                "wound": fields.get("wound") or fields.get("ferida") or fields.get("flaw") or "",
                "relationships": fields.get("relationships") or fields.get("relacoes") or fields.get("relações") or "",
                "summary": " ".join(summary_lines[:3])[:360],
                "fields": fields,
            })
    plan = _read_json(book_dir / "work/approved-plan.json") or {}
    writer_facts = str(plan.get("writer_facts") or "") if isinstance(plan, dict) else ""
    return {
        "cards": cards[:24],
        "writer_facts": writer_facts[:2000],
        "has_source": bool(raw),
    }


def parse_timeline_and_conflicts(book_dir: Path) -> dict:
    """Build chapter timeline entries plus continuity conflicts and open findings."""
    plan = _read_json(book_dir / "work/approved-plan.json") or {}
    entries: list[dict] = []
    if isinstance(plan, dict) and isinstance(plan.get("chapters"), list):
        for ch in plan["chapters"]:
            if not isinstance(ch, dict):
                continue
            entries.append({
                "number": ch.get("number"),
                "title": ch.get("title") or f"Chapter {ch.get('number')}",
                "pov": ch.get("point_of_view") or ch.get("pov") or "",
                "time_window": ch.get("time_window") or ch.get("when") or "",
                "events": ch.get("events") or ch.get("summary") or "",
                "scene_contract": ch.get("scene_contract") or {},
                "knowledge_boundary": ch.get("knowledge_boundary") or {},
                "arc_change": ch.get("arc_change") or "",
            })
    else:
        outline = _read_text(book_dir / "artifacts/07-outline.md")
        for idx, block in enumerate(re.split(r"(?im)^##+\s*chapter\s+", outline)[1:], start=1):
            lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
            entries.append({
                "number": idx,
                "title": lines[0] if lines else f"Chapter {idx}",
                "pov": "",
                "time_window": "",
                "events": " ".join(lines[1:4])[:360],
                "scene_contract": {},
                "knowledge_boundary": {},
                "arc_change": "",
            })

    conflicts: list[dict] = []
    final_meas = _read_json(book_dir / "evaluations/final-measurement.json")
    if isinstance(final_meas, dict):
        ledger = (final_meas.get("issue_ledger") or {}).get("open") or []
        for item in ledger:
            if isinstance(item, dict):
                conflicts.append({"source": "issue_ledger", **item})
            else:
                conflicts.append({"source": "issue_ledger", "summary": str(item)})
        audit_findings = ((final_meas.get("audit") or {}).get("data") or {}).get("findings") or []
        for item in audit_findings:
            conflicts.append({"source": "audit", **(item if isinstance(item, dict) else {"summary": str(item)})})

    promises = list(plan.get("promises") or []) if isinstance(plan, dict) else []
    return {
        "chapters": entries,
        "promises": promises,
        "conflicts": conflicts[:40],
        "has_ledger": (book_dir / "artifacts/09-continuity-ledger.md").is_file(),
    }


def build_emotional_curve(book_dir: Path, *, chapters_meta: list[dict], prose_diagnostics: dict | None) -> dict:
    """Compute planned vs realized emotional/pacing points per chapter for interactive charting."""
    curve_text = _read_text(book_dir / "artifacts/06-emotional-curve.md")
    planned_notes: dict[int, str] = {}
    for m in re.finditer(r"(?im)(?:chapter|cap[íi]tulo)\s*(\d+)\s*[:\-—]\s*(.+)$", curve_text):
        planned_notes[int(m.group(1))] = m.group(2).strip()[:160]

    per_chap_diag: dict[str, dict] = {}
    if isinstance(prose_diagnostics, dict):
        for row in prose_diagnostics.get("chapters") or []:
            if isinstance(row, dict) and row.get("file"):
                per_chap_diag[str(row["file"])] = row

    series: list[dict] = []
    word_counts = [int(c.get("words") or 0) for c in chapters_meta]
    avg_words = (sum(word_counts) / len(word_counts)) if word_counts else 1.0
    for idx, ch in enumerate(chapters_meta, start=1):
        fname = str(ch.get("file") or "")
        path = book_dir / "manuscript/chapters" / fname
        text = _read_text(path)
        dialogue_lines = sum(1 for ln in text.splitlines() if re.match(r"^\s*[\"“—-]", ln))
        total_lines = max(1, len([ln for ln in text.splitlines() if ln.strip()]))
        exclam_q = len(re.findall(r"[!?]", text))
        words = int(ch.get("words") or 0)
        # Heuristic tension index normalized cleanly to 1..10 (descriptive signal, not literary quality).
        diag = per_chap_diag.get(fname, {})
        short_sent_boost = 1.5 if float(diag.get("avg_sentence_words") or 16) < 13 else 0.0
        dialogue_ratio = min(1.0, dialogue_lines / total_lines)
        raw_tension = 4.2 + min(2.4, exclam_q / max(10.0, words / 90.0)) + dialogue_ratio * 2.0 + short_sent_boost
        if words and avg_words:
            raw_tension += max(-0.6, min(0.8, (words - avg_words) / max(300.0, avg_words)))
        tension = round(max(1.0, min(10.0, raw_tension)), 2)
        series.append({
            "chapter": idx,
            "file": fname,
            "title": ch.get("title") or fname,
            "words": words,
            "tension": tension,
            "dialogue_pct": round(dialogue_ratio * 100, 1),
            "planned_note": planned_notes.get(idx, ""),
        })

    return {
        "series": series,
        "curve_markdown": curve_text[:3000],
    }


def build_production_telemetry(book_dir: Path, *, runner_info: dict | None = None) -> dict:
    journal = _read_json(book_dir / ".book-genesis/workflow.json") or {}
    steps = journal.get("steps") or {}
    completed_steps = sum(1 for s in steps.values() if isinstance(s, dict) and s.get("status") == "completed")
    failed_attempts = sum(
        len([a for a in (s.get("attempts") or []) if isinstance(a, dict) and a.get("status") != "completed"])
        for s in steps.values()
        if isinstance(s, dict)
    )
    total_attempts = sum(len(s.get("attempts") or []) for s in steps.values() if isinstance(s, dict))
    approvals = (_read_json(book_dir / ".book-genesis/studio-approvals.json") or {}).get("approved") or {}
    config = _read_json(book_dir / ".book-genesis/project.json") or {}
    return {
        "phase": journal.get("phase"),
        "workflow_status": journal.get("status") or "idle",
        "pending_checkpoint": journal.get("pending_checkpoint"),
        "checkpoint_summary": journal.get("checkpoint_summary"),
        "checkpoint_gates": list(config.get("checkpoint_gates") or []),
        "approved_checkpoints": dict(approvals),
        "mode": config.get("collaboration_mode") or config.get("collaboration") or "autonomous",
        "started_at": journal.get("started_at") or (runner_info or {}).get("started_at"),
        "finished_at": journal.get("finished_at") or (runner_info or {}).get("finished_at"),
        "completed_steps": completed_steps,
        "total_recorded_steps": len(steps),
        "total_attempts": total_attempts,
        "retried_or_failed_attempts": failed_attempts,
        "passes": list(journal.get("passes") or []),
        "last_error": journal.get("error"),
    }


def build_publication_checklist(
    book_dir: Path,
    *,
    completion: dict,
    delivery_status: dict,
    rubric: dict | None,
    has_commercial_kit: bool,
    hook_test: dict | None,
    evaluations_current: bool,
) -> dict:
    """Summarize concrete pre-publication readiness checks without fabricating results."""
    saved = completion["chapters_saved"]
    planned = completion.get("chapters_planned")
    approval = completion.get("editorial_approval", "pending")
    measured = approval != "pending"
    editorial_ok = approval == "approved" and evaluations_current
    delivered = bool(
        completion.get("is_complete") and completion.get("delivery_verified")
        and delivery_status.get("status") == "delivered" and not completion.get("has_stale_epub")
    )
    items = [
        {
            "id": "manuscript_chapters",
            "label": "Complete manuscript chapters",
            "ok": bool(planned and saved == planned),
            "detail": f"{saved} / {planned} chapters" if planned else f"{saved} saved, no chapter target",
        },
        {
            "id": "evaluations_current",
            "label": "Evaluations match current manuscript",
            "ok": measured and evaluations_current,
            "detail": "Not yet measured" if not measured else ("Up to date" if evaluations_current else "Re-evaluation needed"),
        },
        {
            "id": "editorial_rubric",
            "label": "Calibrated rubric gate (floor vs target)",
            "ok": bool(evaluations_current and rubric and rubric.get("passed")),
            "detail": (
                f"Floor {rubric.get('floor')}/10 (calibrated -0.8)"
                if evaluations_current and rubric and rubric.get("floor") is not None
                else ("Re-evaluation needed" if approval == "stale" else "Not yet measured")
            ),
        },
        {
            "id": "editorial_approval",
            "label": "Overall editorial approval",
            "ok": editorial_ok,
            "detail": {
                "approved": "Approved", "gates_not_met": "Editorial criteria not met",
                "stale": "Re-evaluation needed",
            }.get(approval, "Not yet measured"),
        },
        {
            "id": "commercial_kit",
            "label": "Editorial & discovery kit (12/13)",
            "ok": bool(has_commercial_kit),
            "detail": "Generated" if has_commercial_kit else "Pending Phase 7",
        },
        {
            "id": "hook_test",
            "label": "Simulated opening hook test",
            "ok": hook_test is not None,
            "detail": "Recorded" if hook_test is not None else "Pending Phase 7",
        },
        {
            "id": "verified_delivery",
            "label": "Verified EPUB & export receipt",
            "ok": delivered,
            "detail": "Verified" if delivered else ("Stale EPUB" if completion.get("has_stale_epub") else "Awaiting verified export"),
        },
    ]
    blockers = [row["label"] for row in items if not row["ok"]]
    return {
        "items": items,
        "ready_to_publish": len(blockers) == 0,
        "blocking_reasons": blockers,
    }


def approve_checkpoint(book_dir: Path, gate: str, *, note: str = "") -> dict:
    if gate not in CHECKPOINT_GATES:
        raise ValueError(f"Unknown checkpoint gate: {gate}")
    with _book_lock(book_dir):
        path = book_dir / ".book-genesis/studio-approvals.json"
        data = _read_json(path)
        if not isinstance(data, dict):
            data = {"schema_version": 1, "approved": {}, "history": []}
        data.setdefault("approved", {})[gate] = True
        data.setdefault("history", []).append({"gate": gate, "approved_at": _now(), "note": note.strip()[:240]})
        _write_json_atomic(path, data)
        # Clear waiting status on workflow journal ONLY if it is currently paused on this gate.
        wf_path = book_dir / ".book-genesis/workflow.json"
        wf = _read_json(wf_path)
        if isinstance(wf, dict) and wf.get("status") == "awaiting_approval" and wf.get("pending_checkpoint") == gate:
            wf["pending_checkpoint"] = None
            wf["checkpoint_summary"] = f"Author approved {gate}"
            _write_json_atomic(wf_path, wf)
        return data


def update_book_settings(book_dir: Path, payload: dict) -> dict:
    """Safely update non-contract or pre-run Studio settings."""
    with _book_lock(book_dir):
        cfg_path = book_dir / ".book-genesis/project.json"
        config = _read_json(cfg_path)
        if not isinstance(config, dict):
            raise ValueError("Invalid book project configuration")
        wf_exists = (book_dir / ".book-genesis/workflow.json").is_file()

        if "mode" in payload and payload["mode"] in ALLOWED_MODES:
            config["collaboration_mode"] = payload["mode"]
            if payload["mode"] == "collaborative" and not wf_exists:
                gates = payload.get("checkpoints")
                if isinstance(gates, list):
                    config["checkpoint_gates"] = [g for g in gates if g in CHECKPOINT_GATES]
                elif not config.get("checkpoint_gates"):
                    config["checkpoint_gates"] = list(CHECKPOINT_GATES)
        if "title" in payload and str(payload["title"]).strip():
            config["title"] = str(payload["title"]).strip()[:140]
        if "lock_title" in payload and not wf_exists:
            config["lock_title"] = bool(payload["lock_title"])
        _write_json_atomic(cfg_path, config)
        return config


def build_workbench_payload(
    book_dir: Path,
    *,
    chapters_meta: list[dict],
    prose_diagnostics: dict | None,
    runner_info: dict | None,
    completion: dict,
    delivery_status: dict,
    rubric: dict | None,
    has_commercial_kit: bool,
    hook_test: dict | None,
    evaluations_current: bool,
) -> dict:
    return {
        "characters": parse_characters(book_dir),
        "timeline": parse_timeline_and_conflicts(book_dir),
        "emotional_curve": build_emotional_curve(book_dir, chapters_meta=chapters_meta, prose_diagnostics=prose_diagnostics),
        "revisions": list_revisions(book_dir),
        "chat": load_chat_history(book_dir),
        "telemetry": build_production_telemetry(book_dir, runner_info=runner_info),
        "checklist": build_publication_checklist(
            book_dir,
            completion=completion,
            delivery_status=delivery_status,
            rubric=rubric,
            has_commercial_kit=has_commercial_kit,
            hook_test=hook_test,
            evaluations_current=evaluations_current,
        ),
    }
