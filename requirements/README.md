# Pinned dependencies

Hash-pinned for Python 3.12. The ranges live in `pyproject.toml`; these files are the versions that were tested (Linux) or resolved (Windows).

| File | Use | State |
|---|---|---|
| `linux-py312.txt` | run the application on AlmaLinux 8+ (glibc 2.28) | installed and tested |
| `linux-dev-py312.txt` | plus test and lint tools | installed and tested |
| `windows-py312.txt` | run on Windows 10/11 x64 | resolved only, not installed on Windows |
| `windows-dev-py312.txt` | plus test, lint and packaging tools | resolved only |

All files include the text recognition (extra `ocr`: RapidOCR and ONNX Runtime).

Refresh, for each file with its extras and platform:

```bash
uv pip compile pyproject.toml --extra gui --extra ocr --extra dev --python-version 3.12 \
  --python-platform x86_64-manylinux_2_28 --generate-hashes -o requirements/linux-dev-py312.txt
```
