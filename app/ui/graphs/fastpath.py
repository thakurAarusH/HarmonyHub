"""Build QPolygonF straight from NumPy arrays.

Creating thousands of QPointF objects in a Python loop every frame was the
single biggest CPU cost of the graphs; writing into the polygon's memory
directly is ~50x faster (the same trick pyqtgraph uses)."""

import numpy as np
from PyQt5 import QtGui


def polygon(xs: np.ndarray, ys: np.ndarray) -> QtGui.QPolygonF:
    n = len(xs)
    poly = QtGui.QPolygonF(n)
    if n == 0:
        return poly
    ptr = poly.data()
    ptr.setsize(n * 2 * 8)
    arr = np.frombuffer(ptr, dtype=np.float64).reshape(n, 2)
    arr[:, 0] = xs
    arr[:, 1] = ys
    return poly
