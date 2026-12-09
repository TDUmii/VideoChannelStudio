"""Rasterize authored geometric control icons for Qt builds without SVG plugins."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

for path in (Path(__file__).resolve().parent / 'assets').glob('*.svg'):
    renderer = QSvgRenderer(str(path))
    assert renderer.isValid()
    image = QImage(32, 32, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    assert image.save(str(path.with_suffix('.png')))
