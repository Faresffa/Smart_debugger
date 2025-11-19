"""Utility to patch source files based on JSON instructions from an LLM.

The module exposes apply_patch, which orchestrates the following steps:

1. Parse and validate the patch instructions.
2. Read the target file and create a backup copy before editing.
3. Apply the required atomic operations (delete, insert, replace).
4. Verify the resulting content before saving.
5. Return a structured report that can be processed by an automated agent.
"""

import argparse
import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence


class PatchError(Exception):
    """Raised when a patch cannot be applied safely."""


class PatchLogger:
    """Simple in-memory logger for tracking modifications."""

    def __init__(self) -> None:
        self._entries: List[Dict[str, str]] = []

    def log(self, action: str, detail: str) -> None:
        self._entries.append({"action": action, "detail": detail})

    @property
    def entries(self) -> List[Dict[str, str]]:
        return list(self._entries)


def _load_lines(file_path: Path) -> List[str]:
    try:
        return file_path.read_text(encoding="utf-8").splitlines(keepends=True)
    except FileNotFoundError as exc:
        raise PatchError(f"File not found: {file_path}") from exc


def _create_backup(file_path: Path, logger: PatchLogger) -> Path:
    backup_path = file_path.with_name(f"{file_path.name}.bak")
    counter = 1
    while backup_path.exists():
        backup_path = file_path.with_name(f"{file_path.name}.bak.{counter}")
        counter += 1
    shutil.copy2(file_path, backup_path)
    logger.log("backup", f"Backup created at {backup_path}")
    return backup_path


def _write_lines(file_path: Path, lines: Sequence[str]) -> None:
    file_path.write_text("".join(lines), encoding="utf-8")


def _ensure_newline(text: str, newline: str) -> str:
    if text.endswith(("\n", "\r")):
        return text
    return text + newline


def _detect_newline(lines: Sequence[str]) -> str:
    for line in lines:
        if line.endswith("\r\n"):
            return "\r\n"
    return "\n"


def _detect_indent(reference: Optional[str]) -> str:
    if not reference:
        return ""
    stripped = reference.lstrip(" \t")
    return reference[: len(reference) - len(stripped)]


def _normalize_line_number(
    line_no: int, total_lines: int, *, allow_end: bool = False
) -> int:
    if line_no < 0:
        raise PatchError("Line numbers must be positive.")
    if total_lines == 0:
        if allow_end and line_no in (0, 1):
            return 0
        if line_no in (0, 1):
            return 0
        raise PatchError("Cannot reference lines in an empty file.")
    if line_no == 0:
        raise PatchError("Line numbers start at 1.")
    if line_no > total_lines:
        if allow_end and line_no == total_lines + 1:
            return total_lines
        raise PatchError(f"Line {line_no} is out of range (max {total_lines}).")
    return line_no - 1


def _prepare_line(
    text: str,
    *,
    reference_line: Optional[str],
    newline: str,
) -> str:
    if text.strip() == "":
        prepared = text
    elif text.startswith((" ", "\t")):
        prepared = text
    else:
        indent = _detect_indent(reference_line)
        prepared = f"{indent}{text}"
    return _ensure_newline(prepared, newline)


def _verify_integrity(lines: Sequence[str]) -> None:
    if not isinstance(lines, Sequence):
        raise PatchError("Internal error: lines buffer is invalid.")
    for line in lines:
        if not isinstance(line, str):
            raise PatchError("Internal error: non-string line detected.")


def _parse_replacement(spec: Any) -> Dict[str, Any]:
    if isinstance(spec, dict):
        line_no = spec.get("line")
        text = spec.get("text") or spec.get("new_line")
    else:
        raise PatchError("Replacement instruction must be a JSON object.")
    if line_no is None or text is None:
        raise PatchError("Replacement requires 'line' and 'text'.")
    return {"line": int(line_no), "text": str(text)}


def apply_patch(file_path: str, patch_instructions: Any) -> Dict[str, Any]:
    """Apply patch instructions to the provided file path."""
    logger = PatchLogger()
    path = Path(file_path)

    if isinstance(patch_instructions, str):
        try:
            patch_instructions = json.loads(patch_instructions)
        except json.JSONDecodeError as exc:
            raise PatchError(f"Invalid JSON instructions: {exc}") from exc

    if not isinstance(patch_instructions, dict):
        raise PatchError("Patch instructions must be a JSON object.")

    lines = _load_lines(path)
    newline = _detect_newline(lines) if lines else "\n"

    delete_line = patch_instructions.get("delete_line")
    add_before = patch_instructions.get("add_before")
    add_after = patch_instructions.get("add_after")
    new_line = patch_instructions.get("new_line")
    replacement = patch_instructions.get("replacement")
    explanation = patch_instructions.get("explanation")

    modified_lines: List[int] = []
    patch_types: List[str] = []
    backup_path: Optional[Path] = None

    def ensure_backup() -> None:
        nonlocal backup_path
        if backup_path is None:
            backup_path = _create_backup(path, logger)

    if explanation:
        logger.log("info", f"Explanation: {explanation}")

    if delete_line is not None:
        delete_index = _normalize_line_number(int(delete_line), len(lines))
        ensure_backup()
        removed = lines.pop(delete_index)
        logger.log("delete", f"Removed line {delete_line}: {removed.rstrip()}")
        modified_lines.append(int(delete_line))
        patch_types.append("delete")

    insertion_target = None
    insertion_mode = None
    if add_before is not None and add_after is not None:
        raise PatchError("Specify only one of add_before or add_after.")
    if add_before is not None:
        insertion_target = int(add_before)
        insertion_mode = "before"
    elif add_after is not None:
        insertion_target = int(add_after)
        insertion_mode = "after"

    if insertion_target is not None:
        if new_line is None:
            raise PatchError("Insertion requires 'new_line' content.")
        allow_end = insertion_mode == "after"
        index = _normalize_line_number(
            insertion_target, len(lines), allow_end=allow_end
        )
        insert_at = index if insertion_mode == "before" else index + 1
        reference_index = (
            index if insertion_mode == "before" else index - 1
        )
        reference_line = (
            lines[reference_index] if 0 <= reference_index < len(lines) else None
        )
        ensure_backup()
        prepared_line = _prepare_line(str(new_line), reference_line=reference_line, newline=newline)
        lines.insert(insert_at, prepared_line)
        logger.log(
            "insert",
            f"Inserted line near {insertion_target} ({insertion_mode}).",
        )
        modified_lines.append(insert_at + 1)
        patch_types.append("insert")

    if replacement is not None:
        rep = _parse_replacement(replacement)
        rep_index = _normalize_line_number(rep["line"], len(lines))
        ensure_backup()
        old_line = lines[rep_index]
        reference_line = old_line
        new_text = _prepare_line(rep["text"], reference_line=reference_line, newline=newline)
        lines[rep_index] = new_text
        logger.log(
            "replace",
            f"Replaced line {rep['line']}: {old_line.rstrip()} -> {new_text.rstrip()}",
        )
        modified_lines.append(rep["line"])
        patch_types.append("replace")

    if not patch_types:
        return {
            "status": "noop",
            "file": str(path),
            "modified_lines": [],
            "patch_types": [],
            "logs": logger.entries,
        }

    _verify_integrity(lines)
    _write_lines(path, lines)

    return {
        "status": "success",
        "file": str(path),
        "modified_lines": sorted(set(modified_lines)),
        "patch_types": patch_types,
        "backup": str(backup_path) if backup_path else None,
        "logs": logger.entries,
    }


def _load_patch_payload(patch_arg: Optional[str], patch_file: Optional[str]) -> Any:
    if not patch_arg and not patch_file:
        raise PatchError("Provide patch instructions via --patch or --patch-file.")
    if patch_arg and patch_file:
        raise PatchError("Use only one of --patch or --patch-file.")
    payload: str
    if patch_file:
        payload = Path(patch_file).read_text(encoding="utf-8")
    else:
        payload = patch_arg or ""
    return json.loads(payload)


def main(argv: Optional[Sequence[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Apply JSON patches to a source file.")
    parser.add_argument("file", help="Path to the file to patch.")
    parser.add_argument(
        "--patch",
        help="JSON string describing the patch instructions.",
    )
    parser.add_argument(
        "--patch-file",
        help="Path to a JSON file containing the patch instructions.",
    )

    args = parser.parse_args(argv)

    try:
        instructions = _load_patch_payload(args.patch, args.patch_file)
        report = apply_patch(args.file, instructions)
    except PatchError as exc:
        raise SystemExit(f"Patch failed: {exc}") from exc

    print(json.dumps(report, indent=2))


