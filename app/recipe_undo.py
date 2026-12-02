"""TRAKKART recipe undo: light parameter stack (dicts, never images).

Each entry is `(preset_dict, preset_name)`. `push` ignores exact
duplicates; `undo`/`redo` stash the caller's current state on the
opposite stack (new branch clears redo). Cap 50 (dicts are KBs).
"""

from __future__ import annotations

import copy


class RecipeUndo:
    """Undo/redo over recipe dicts. All states are deep-copied in/out."""

    def __init__(self, limit: int = 50) -> None:
        self.limit = max(1, int(limit))
        self._stack: list[tuple[dict, str]] = []
        self._redo: list[tuple[dict, str]] = []

    def push(self, state: dict, name: str = "") -> bool:
        """Push a state; False when identical to the top (no-op)."""
        entry = (copy.deepcopy(dict(state or {})), str(name or ""))
        if self._stack and self._stack[-1] == entry:
            return False
        self._stack.append(entry)
        if len(self._stack) > self.limit:
            self._stack.pop(0)
        self._redo.clear()
        return True

    def undo(self, current: dict | None = None,
             name: str = "") -> tuple[dict, str] | None:
        """Pop one step; stash `current` on redo when given."""
        if not self._stack:
            return None
        if current is not None:
            self._redo.append((copy.deepcopy(dict(current)), str(name or "")))
            if len(self._redo) > self.limit:
                self._redo.pop(0)
        return self._stack.pop()

    def redo(self, current: dict | None = None,
             name: str = "") -> tuple[dict, str] | None:
        """Pop one redo step; stash `current` back on undo."""
        if not self._redo:
            return None
        if current is not None:
            entry = (copy.deepcopy(dict(current)), str(name or ""))
            if not self._stack or self._stack[-1] != entry:
                self._stack.append(entry)
                if len(self._stack) > self.limit:
                    self._stack.pop(0)
        return self._redo.pop()

    def clear(self) -> None:
        self._stack.clear()
        self._redo.clear()

    def can_undo(self) -> bool:
        return bool(self._stack)

    def can_redo(self) -> bool:
        return bool(self._redo)


__all__ = ["RecipeUndo"]
