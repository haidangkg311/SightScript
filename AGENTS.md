# Notes for coding agents

- Read `docs/architecture.md` and `docs/limitations.md` first.
- `domain/` is pure: no I/O, no clock access, no Qt. Windows imports stay inside `backends/windows/` functions.
- The owner wants tools, not finished workflows. `training/program.py` (pictures, functions, main, tables) and `training/run.py` (carrying them out) hold only what the owner built. Put no knowledge about any program into them and guess nothing: an error without a wire keeps the picture under Unknown. The one sample, the function "Open program", is made only by its button and has empty pictures.
- It works like code: functions have local names, inputs and outputs and never touch `$name` or `@` (`$90` is only a number, a constant); only main (page Run; the tab that is open, never two at once) starts anything; watches do nothing until main switches them on.
- Two kinds of wires: the order (`to`) and values (`→box.dot` in a field). Input, output and skipping boxes are never part of the order. A wire without a value is an error, never 0. A skipping box covers only pictures that are not seen; keep every other error an error.
- SightScript is meant for any program. Put nothing about a particular game or product into code, texts, tests or examples. Do not add a scheduler or fixed workflows without asking.
- Input is sent only through `backends/windows/click.py`, in runs that the owner starts. Never act on the login screen. While the owner uses other windows a window is read with `behind.py`, but a covered window never gets input: it is fetched to the front, looked at again, pressed visibly, and the focus is given back. Window messages as input stay forbidden.
- Any number of windows (`persistence/windows.py`): a mark is looked for only in the window it belongs to; only windows of the list are ever read. Keys are never used again.
- Fixed limits: nothing is typed, a single run is limited in minutes and presses, an endless run ends after the number of errors in a row that the owner wrote, a failed box is repeated only as often as the owner wrote, marks that spend something ask every time. Do not extend this to scheduled starts without asking.
- Variables (`$food`) and cells (`@B2`, `training/formula.py`) belong to the owner: overwrite only when a box says so, never turn an empty or unreadable value into 0 or into "no".
- Never add code that reads process memory, hooks, injects, hides, imitates human behaviour or bypasses logins. A test fails if input is sent anywhere else.
- Tests with the pretend program say nothing about the real one. Mark tests that did not run as NOT RUN.
- Every user-visible text needs a key in both `i18n/en.json` and `i18n/vi.json`; every stable code needs `code.<CODE>`. `tests/ui/test_i18n.py` checks both.
- No artwork of others, real screenshots or paths of a computer in the repository, also not inside pictures.
- Before finishing: `python scripts/regression.py`.
