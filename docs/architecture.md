# Architecture

One Python process, one window, one SQLite database. Dependencies point inward.

```text
ui/ (Qt)      cli.py
   \          /
   runtime.py             opens the store and the two windows
      |
training/                 program.py  screens, marks, functions, main, tables: one file
                          run.py      carries out main and its calls
                          look.py     finds and reads marks in one picture
                          formula.py  variables, local names, cells, formulas
                          match.py    comparing pictures
      |
vision/  persistence/  domain/        frames and text recognition; SQLite; settings, clock, errors
      |
backends/frames.py   backends/windows  capture, click, reading behind other windows, the desktop icon
```

## Windows

Every window of the owner's list (`persistence/windows.py`) is a frame source of its own; `backends/windows/client.py` holds them in `Windows`. Each finds its window by program and title and refuses when none or several fit. A picture is taken only from the window in front, or, when the owner allows it, from a covered one with `PrintWindow`. The list belongs to the computer and is stored with the settings; what was taught refers to a window by its key.

Each screen belongs to the window it was captured from, and its marks are looked for only there. The owner can change this, or allow any window.

## A run

A run is a stack of calls, main at the bottom. Each call has its own local names. `ProgramRun.step()` does one small part of the box on top and returns.

1. Take a picture of every window in which the box on top or a watch has something to look for (`_windows`, `_look_into`). `Views` asks the picture of the window to which a mark belongs, or all of them when it belongs to none. A closed window counts as "not seen"; when all windows that a box needs are minimized or black, the run waits. A window with `unless` is left out while that other window is open.
2. Watches that main switched on look first. One that sees its picture is put on the stack; the box below keeps its place and its remaining time. Watches never step in during a press or while a question is open.
3. The box on top works with the picture. Before every press the mark is looked for again, and the click checks window, size, place and pointer.
4. The result chooses the wire. A box with `delay` begins only that long after the screen may have changed last (`ProgramRun.moved`); watches still look meanwhile. Times and repeats that a box does not set come from `defaults` in the program (`Program.value`). An error without a wire keeps the picture and lets the function fail; the call box in the caller then takes its own error wire.
5. Outputs are handed over only when the function has worked.
6. In endless mode main starts again after a pause. Too many failed rounds in a row end the run.

### Two kinds of wires

- **Order**: `to` of a box names the next box, or a port of a gathering box as `n5.p2`.
- **Values**: a field that holds `→n3.value` takes the value `value` of box `n3`. `Program.slots` and `Program.gives` say what a box takes and gives; `connect`, `unplug` and `prune` keep the links valid. During a run each call keeps the values of its boxes. An output box of main writes as soon as its value arrives. A missing value is the error `LINK_EMPTY`.

`spread` and `gather` put themselves on the list `frames` of the call and are entered again when a way ends, like a parallel box. Ports are sorted by name. `skip` lists the boxes it points to; `_skipping` looks for one from the failing box upwards through the calls and is asked only for the codes in `UNSEEN`.

The run is advanced by a Qt timer and never waits inside, so the window stays usable and the emergency stop works at once. Clock, windows, reader and store are passed in; the tests use pretend ones. While a run is active, nothing that was taught can be changed.

## Recognition

A mark is compared at its taught place, at other window sizes scaled. Further pictures of the same mark teach which pixels do not change. Text is read by RapidOCR on the CPU, offline, twice with different margins; different answers count as unreadable.

## Storage

`profiles/program/program.json` with its folders `pictures/` and `unknown/` holds everything taught. It is written atomically after each change, with one copy of the version before. Schema 3 brought boxes for inputs and outputs, schema 4 the defaults in the settings, schema 5 the short cells (`@A1`), schema 6 the tabs, schema 7 components. `tabs` holds every main (chosen in `ui/chooser.py`) with its way of running, `tab` says which is open; `Program.main` and `drawing(MAIN)` give the open one, `drawings()` gives all. An older file is converted when it is opened, and a copy stays as `program.schema<number>.json`. A damaged file is reported and never overwritten. `data/live.db` (WAL, numbered migrations) holds the entries of the page List (table `accounts`), global variables, settings and the log. `preferences.json` holds language and colours. Times are ISO-8601 UTC.

`training/components.py` keeps components (`data["components"]`: name, fields with the key first, entries as they were typed) apart from the tables, which only show them with formulas. `formula.spots` finds `$name[…].field` in a text, so that fields and keys can be renamed everywhere. `convert_arrays` takes over arrays of schema 6; the old file stays as `program.schema6.json`. `ui/componentbox.py` has the tab and what opens at a cell.

`training/copying.py` copies boxes of a drawing and pastes them: keys are given anew, wires between the copied boxes follow. What was copied is kept in the page context, so it reaches every function and main.

`training/sight.py` says why a mark is recognized or not (`ProgramRun.sights`, kept in `End.sights` after an error); `ui/sightview.py` shows it in the bar, on the page Run and in the frame of an error. `Look.other` looks for the next similar place and is used only for this.

`ui/notices.py` shows errors above the pages; `Context.notify` adds one, `Context.report` adds several with the box each is about (`Program.faults`, `End.at`), and `MainWindow.go_to_box` opens it.

`ui/names.py` shows the lists of names on the pages Tables, Run and Teach. `Program.globals_read`, `global_kind` and `locals_of` say who writes and uses a name, `constants` which are locked, and `rename_variable` and `rename_name` change it everywhere. The last values inside functions are kept only in memory (`Context.seen`).
