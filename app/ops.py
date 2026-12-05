"""TRAKKART image ops: rotate/flip/invert + undo history (cap 20)."""

from __future__ import annotations

from PIL import Image


def rotate_left(img: Image.Image) -> Image.Image:
    return img.transpose(Image.Transpose.ROTATE_90)


def rotate_right(img: Image.Image) -> Image.Image:
    return img.transpose(Image.Transpose.ROTATE_270)


def flip_h(img: Image.Image) -> Image.Image:
    return img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)


def flip_v(img: Image.Image) -> Image.Image:
    return img.transpose(Image.Transpose.FLIP_TOP_BOTTOM)


def invert(img: Image.Image) -> Image.Image:
    from PIL import ImageOps

    return ImageOps.invert(img.convert("RGB"))


class ImageHistory:
    """Undo/redo stacks capped by count and estimated bytes.

    Each stack keeps at most ``limit`` entries and ``max_bytes`` estimated
    bytes, evicting oldest-first and always keeping one entry. `push` starts
    a new branch (clears redo).
    """

    def __init__(
        self,
        limit: int = 20,
        max_bytes: int = 512 * 1024 * 1024,
    ) -> None:
        self.limit = max(1, int(limit))
        self.max_bytes = max(1, int(max_bytes))
        self._stack: list[Image.Image] = []
        self._redo: list[Image.Image] = []
        self._stack_bytes = 0
        self._redo_bytes = 0

    @staticmethod
    def _nbytes(img: Image.Image) -> int:
        """Estimated in-memory size; avoids `tobytes()`, which copies."""
        return img.width * img.height * len(img.getbands())

    def _trim(self, stack: list[Image.Image], nbytes: int) -> int:
        """Evict oldest entries until within caps; returns the new byte total."""
        while len(stack) > 1 and (
            len(stack) > self.limit or nbytes > self.max_bytes
        ):
            nbytes -= self._nbytes(stack.pop(0))
        return nbytes

    def push(self, img: Image.Image) -> None:
        copy = img.copy()
        self._stack.append(copy)
        self._stack_bytes += self._nbytes(copy)
        self._stack_bytes = self._trim(self._stack, self._stack_bytes)
        self._redo.clear()
        self._redo_bytes = 0

    def undo(self, current: Image.Image | None = None) -> Image.Image | None:
        """Pop one undo step; stash `current` on the redo stack when given."""
        if not self._stack:
            return None
        if current is not None:
            copy = current.copy()
            self._redo.append(copy)
            self._redo_bytes += self._nbytes(copy)
            self._redo_bytes = self._trim(self._redo, self._redo_bytes)
        img = self._stack.pop()
        self._stack_bytes -= self._nbytes(img)
        return img

    def redo(self, current: Image.Image | None = None) -> Image.Image | None:
        """Pop one redo step; stash `current` back on the undo stack."""
        if not self._redo:
            return None
        if current is not None:
            copy = current.copy()
            self._stack.append(copy)
            self._stack_bytes += self._nbytes(copy)
            self._stack_bytes = self._trim(self._stack, self._stack_bytes)
        img = self._redo.pop()
        self._redo_bytes -= self._nbytes(img)
        return img

    def clear(self) -> None:
        self._stack.clear()
        self._redo.clear()
        self._stack_bytes = 0
        self._redo_bytes = 0

    def __len__(self) -> int:
        return len(self._stack)

    @property
    def can_undo(self) -> bool:
        return bool(self._stack)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)
