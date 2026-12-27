# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Vision package. Images here are small, so OpenCV's thread pool only adds overhead."""

import cv2

cv2.setNumThreads(1)
