# Packages used

SightScript itself is under the [PolyForm Noncommercial License 1.0.0](LICENSE). It installs these packages, which keep their own licenses. Read from the installed packages on 2026-12-25; the exact versions are in `requirements/`.

| Package | Used for | License |
|---|---|---|
| PySide6-Essentials, shiboken6 | windows and drawings | LGPL-3.0, or GPL-2.0, or GPL-3.0 |
| opencv-python-headless | recognizing pictures | Apache-2.0 |
| numpy | pictures as numbers | BSD-3-Clause and others |
| Pillow | drawing the icon | MIT-CMU |
| rapidocr | reading text, brings its models | Apache-2.0 |
| onnxruntime | runs the models | MIT |
| mss | pictures of the screen on Windows | MIT |
| certifi, tqdm | parts of rapidocr | MPL-2.0 (tqdm also MIT) |
| flatbuffers, requests | parts of rapidocr and onnxruntime | Apache-2.0 |
| charset-normalizer, colorlog, pyclipper, PyYAML, six, urllib3 | parts of rapidocr | MIT |
| idna, omegaconf, protobuf, shapely | parts of rapidocr and onnxruntime | BSD-3-Clause |
| packaging | part of onnxruntime | Apache-2.0 or BSD-2-Clause |
| colorama | part of colorlog and tqdm on Windows | BSD-3-Clause |

Qt and PySide6 are used unchanged and as separate files, as the LGPL asks. Whoever gives away a packaged executable has to add the texts of these licenses and must leave the Qt files replaceable. No executable has been published.
