# Verification plan

Tests carry the plan IDs as `@pytest.mark.vplan("V..")`. `scripts/regression.py` counts the results per ID; current numbers are in `reports/release/report.md`.

| ID | Subject | Main tests |
|---|---|---|
| V16, V23 | teaching from the windows, damaged files | `tests/unit/test_program.py`, `tests/ui/test_teach.py` |
| V17 | recognition from pixels, numbers | `tests/unit/test_program.py`, `tests/unit/test_run.py` |
| V18 | languages, no clipped text | `tests/ui/test_i18n.py`, `tests/ui/test_window.py` |
| V19 | migrations, interrupted writes, privacy | `tests/integration/test_persistence.py` |
| V20 | no input outside the one allowed file | `tests/integration/test_platforms.py` |
| V21 | commands and installation | `tests/ui/test_window.py`, `scripts/clean_install_check.sh` |
| V22 | desktop | `tests/ui/test_window.py` |
| V24 | functions, main, watches, variables, tables, window logic with fakes | `tests/unit/test_run.py`, `tests/unit/test_ports.py`, `tests/unit/test_formula.py`, `tests/ui/test_teach.py`, `tests/integration/test_platforms.py` |
| V25 | update, restart, reload | `tests/integration/test_update.py`, `tests/ui/test_window.py` |

The pretend program is in `tests/ui/desktop.py` and `tests/pretend.py`, its reader in `tests/glyphs.py`. It only shows screens and reacts to clicks; it uses no code of the application to decide what is right.
