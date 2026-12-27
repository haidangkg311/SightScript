# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The icon of the application, drawn here: a frame that has found something, and a mark for "press"."""

from __future__ import annotations

import struct

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF

SIZES = (16, 24, 32, 48, 64, 128, 256)


def pixmap(size: int) -> QPixmap:
    out = QPixmap(size, size)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 64, size / 64)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#2566a8"))
    p.drawRoundedRect(QRectF(2, 2, 60, 60), 13, 13)
    p.setPen(QPen(QColor("#ffffff"), 5.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    for x, y, dx, dy in ((14, 14, 1, 1), (50, 14, -1, 1), (14, 50, 1, -1), (50, 50, -1, -1)):
        p.drawPolyline(QPolygonF([QPointF(x + 10 * dx, y), QPointF(x, y), QPointF(x, y + 10 * dy)]))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#4fc78e"))
    p.drawPolygon(QPolygonF([QPointF(25, 20), QPointF(25, 44), QPointF(45, 32)]))
    p.end()
    return out


def icon() -> QIcon:
    out = QIcon()
    for size in SIZES:
        out.addPixmap(pixmap(size))
    return out


def ico() -> bytes:
    """The same as a Windows icon file; each size is a PNG inside."""
    images = []
    for size in SIZES:
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        pixmap(size).save(buffer, "PNG")
        images.append(bytes(buffer.data().data()))
    head, place = struct.pack("<HHH", 0, 1, len(SIZES)), 6 + 16 * len(SIZES)
    for size, image in zip(SIZES, images, strict=True):
        head += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(image), place)
        place += len(image)
    return head + b"".join(images)
