# SightScript

**Teach your computer by pictures. Build functions from them. No code needed.**

[Tiếng Việt](README.vi.md)

SightScript is a Windows desktop application. You choose a window, draw frames around what matters, and say what each frame is for: press it, read the number in it, recognize it. You join these pieces to functions in a drawing, call them from a main program, and run it. It knows nothing about any program; everything it does was built by you.

![A function as a drawing](docs/screenshots/teach_board_en.png)

It compares pictures with the ones you marked and reads text on your own computer. It does not train an AI model and sends nothing away.

## What is in it

- **Functions like in a program**: inputs, outputs, names of their own, loops, conditions such as `$a > 1 && $b < 2`, functions that call others, and functions that keep watch and step in when something shows up.
- **Tables like a spreadsheet**: `$variables`, cells `@B2`, components `$farm[$id].food`, constants `$90`, copy and paste with Excel.
- **Errors teach**: when something is not found, the picture is kept, and you teach what was missing on that very picture.
- **Works behind other windows**: a covered window is read, and comes to the front only for the moment of a press.
- **You stay in control**: it runs only when you start it, asks before buttons that you marked as costly, and has an emergency stop.
- English and Vietnamese, dark and light.

## State

This is an early version, 0.1.0. The automatic tests use a pretend program, so try every function step by step with yours. Read [limitations](docs/limitations.md) too.

**Automatic clicks may be against the rules of a program or an online service, and may cost you an account.** Check the rules, and use SightScript only where you may. It works visibly and does nothing to hide.

## Start on Windows 10 or 11

1. Install Python 3.12: `winget install -e --id Python.Python.3.12 --scope user`
2. Download this folder and double click **`Start.cmd`**. The first time it sets everything up, which takes some minutes.
3. Windows asks for administrator rights. They are needed only when the program you want to press in runs as administrator itself.

The icon **SightScript** appears in the folder; both do the same. An icon with these rights runs the files of this folder as administrator, so let nobody else write there.

By hand, without administrator rights:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\bootstrap_windows.ps1
.\.venv\Scripts\python.exe -m sightscript
```

## Try it without another program

`examples/practice_window.py` opens a small window with buttons, numbers that change, a slow page, a moving background and an offer that gets in the way:

```powershell
.\.venv\Scripts\python.exe examples\practice_window.py
```

The [user guide](docs/training_guide_en.md) shows step by step how to teach with it.

## Pages

| Page | Use |
|---|---|
| Tables | cells, components and global variables |
| Run | the main program: calls your functions, once or endlessly |
| Teach | choose the windows, capture and mark pictures, build functions as drawings |
| List | IDs and names that you use often |
| Activity Log, Settings | what happened; language, colours, usual values |

**Reload** opens the application again with the files that are on this computer. **Update** downloads the newest version from the Git remote of this folder first; changed files are never overwritten.

## Your data

Everything stays on your computer: `%LOCALAPPDATA%\sightscript` on Windows, `~/.local/share/sightscript` on Linux, or the folder in `SIGHTSCRIPT_HOME`. What you taught is in `profiles/program`, the rest in `data/live.db`. To uninstall, delete the folder of the application and the data folder.

## Development

Windows cannot be captured on Linux, but everything else can be worked on there. Nothing is installed outside `.venv`.

```bash
scripts/bootstrap_linux.sh
.venv/bin/python -m sightscript
python scripts/regression.py      # lint, types and all tests in parallel
scripts/clean_install_check.sh    # wheel in a fresh environment
```

[Contributing](CONTRIBUTING.md) · [architecture](docs/architecture.md) · [test plan](docs/vplan.md) · [changes](CHANGELOG.md) · [security](SECURITY.md)

## License

Copyright 2026 Thai Hai Dang. [PolyForm Noncommercial License 1.0.0](LICENSE).

The source is there for everybody to read, study, change and share, for any purpose that is not commercial: learning, research, hobby, schools, charities. Commercial use is not allowed. This summary does not replace the license. It is not an open source license in the usual sense, because that would have to allow commercial use.

Packages used keep [their own licenses](THIRD_PARTY.md).
