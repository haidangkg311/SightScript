# User guide

The application knows nothing about the programs you use. You teach with pictures, build **functions** from them, and call the functions on the page **Run**. Every change is saved at once. The pictures below use artificial screens.

| Page | In programming |
|---|---|
| Teach | where functions are written; nothing runs here |
| Run | `main()`: only functions called here do anything |
| Tables | global variables `$x` and cells `@B2` |

## 0. Open the application from an icon

Open the folder of the application, double click **Start** (`Start.cmd`) and answer **Yes** when Windows asks. The application opens and puts the icon **SightScript** into the same folder; later use either one.

For an icon on the desktop press **Settings → Desktop icon → Create icon**.

- **Run as administrator**: Windows asks at every start; answer **Yes**. This is needed when the program you want to press in runs as administrator, because Windows otherwise refuses the clicks of the application.
- **Reload** and **Update** work as before and do not ask again.
- There is no black window. Error messages are in `logs\app.log` in the data folder.
- After moving the folder of the application, use **Start** once; the icon in the folder is then made anew.

## 1. Practise first

`examples/practice_window.py` opens a window that is made for practising (see the [README](../README.md)). With it you learn everything below without another program:

1. Choose the window **Practice 1** in section 2 below and capture it. Mark **START** as something to press.
2. Press START yourself, wait for **HOME** and capture again. Mark the number beside STONE as something to read, and **COLLECT** as something to press.
3. Build a function: press START → recognize HOME → read the number → press COLLECT. Call it on the page **Run**.
4. Sometimes **SPECIAL OFFER** covers the page. Mark its **X**, make a watch from it and switch it on in main.
5. The background moves and the page loads slowly. When something is not recognized, open **Unknown** and teach the box on that picture. `--calm` turns the difficulties off.

## 2. Choose the windows and capture

![The tab Windows](screenshots/teach_windows_en.png)

1. **Teach → Pictures → Windows**: the list has **Window 1**, **Window 2** and so on. Choose a line and press **Choose window** to point at a real window that is open. **Add a window** when you need more; **Rename** gives it a name of your own, such as "Browser".
   - **Choose icon**: lets main open that program for you.
   - **Skip while open**: choose another window. While that one is open, a run does not look at this one. Good for a launcher, so that its start button is not pressed again.
2. Choose the window to capture at the top left and press **Capture window**. It comes to the front, the picture is taken, and it goes back behind or is minimized as before. If Windows does not allow it, you are asked to click the window yourself.
3. Drag the mouse around something. The application asks what it is for:
   - **Click it**: a button or an icon.
   - **Read a number or text**: amounts, IDs, states. `100K` becomes 100,000; `3/5` becomes 3.
   - **Wait until it is seen**: something only this screen has, to recognize the screen.
   - For a drag, first switch on the tick for drawing a line, then draw from start to end.
4. The mark is kept in the **Library**. To get the matching box in the open function as well, tick **Add a box to the function**; it is joined behind the chosen box.

Every picture belongs to the window it was taken from. A box looks into the window of its picture, so one function can read a number in Window 1 and press in Window 2. Watches do the same. Only one thing is pressed at a time, since there is one mouse.

- With several windows, switch on **Go on while I use other windows** on the page **Run**.
- When a press in one window shows its result in another, fill in **Then this must be seen** with a picture of that other window. Otherwise the application thinks that the press had no effect.
- To try several windows, open the practice window twice, the second time with `--number 2`.

One picture can carry many marks. The tab **Library** holds all screens and marks. There you can say that a button spends something (it is then asked every time; the application cannot know this by itself), teach it from further pictures when it is recognized only now and then, and let it be looked for anywhere in the window.

**To make the application recognize a picture more surely**

- Draw the frame inside the button, around the symbol or text only. Everything in the frame is compared, so background in it counts too.
- **Round frame**: for round buttons; only what is inside the circle counts. For a picture you have already, tick **Only the round part counts** in the **Library**.
- **Learn from this picture**: capture the button in front of another background and press it. From the second picture on, whatever differs between them is left out.
- The last column of the **Library** gives the result on the picture that is shown: `✓ 97% / 92%` is 97% alike where 92% are needed.
- **Match threshold**: 92% at first. Change it for all pictures under **Settings → Defaults for boxes**, or for one in the **Library**. Below 88 a similar button may be pressed by mistake.
- When a picture is not seen the log says `at most 89% alike, 92% needed`. `Not on two pictures in a row` means that it flickers or that the screen is still changing.

## 3. Build a function

![The diagram](screenshots/teach_board_en.png)

1. **Teach → Diagram → New function**, and give it a name.
2. Drag tools from the left into the diagram, or click them to add them after the chosen box.
3. Drag from a dot on the right side of a box to another box to join them. Drop it in the open to be asked for a new box.
4. Click a box to change its details on the right.
5. Several boxes at once, on the pages **Teach** and **Run**:
   - **Choose**: drag over an empty place; every box that is touched is chosen. **Ctrl** and a click adds or takes away one, **Ctrl+A** chooses all. Dragging one of them moves all.
   - **Copy and paste**: **Ctrl+C**, then **Ctrl+V** at the pointer, or the **right button → Paste**. Also into another function or another main. Boxes of a function fit only into functions, boxes of main only into a main.
   - Wires between the copied boxes come along; those of the order that lead to other boxes do not. A value from a box that was not copied is still taken from there in the same diagram; in another one you join it again.
   - A function has one box for each input: where the input exists already, its box is used.
   - **Delete** removes all that are chosen, after a question.
   - **Move the diagram**: hold the right (or the middle) button and drag.

| Box | What it does | Wires |
|---|---|---|
| Recognize picture | waits for one of its pictures | seen, not seen |
| Click | waits for the picture and clicks it, once or more | done, error |
| Drag | drags along the line you drew | done, error |
| Scan data | reads an area into a variable | done, error |
| Which screen? | takes the wire of the picture it sees | one per picture, error |
| In parallel | watches several pictures at once; a picture with **click it** is clicked and watching goes on, a picture with **EXIT** leaves along its wire | one per picture, error |
| Condition | compares data, once or several times, needs no picture | true, false, no value |
| Loop | runs what hangs on **each time** again and again; it comes back by itself | each time, done, error |
| One into many | one wire in, 2 to 8 out, one after the other | one per port, all done |
| Many into one | 2 to 8 wires in, runs what follows | each one, all done |
| Input, Output | bring values in and out | purple dots only |
| Skip | a picture that is not seen is no error | dashed wires to boxes |
| Set, Wait, Open program, Call function, Switch off watch, Ask me, End | as named | |

- **Delay**: the box lets the screen load before it looks. Seconds, a variable or a calculation; empty means as in the **Settings**. It is 1 second unless you change it, at every box that uses a picture. It counts from when the screen may have changed last, so several readings in a row wait only once. When a box reads too early, raise the delay of that box; 0 looks at once. **Wait at most** starts after the delay.
- **Try again**: when a press changes nothing it is repeated, 3 times unless you change it, 3 seconds apart; then it is an error. With a picture at **Then this must be seen** the box waits for exactly that, which is safer. Where a press never changes the screen, write 0. A button that spends something still asks every time.
- These fields are under **More** at Click and Drag, together with the **Hold time** of the mouse button.
- **Click point**: the middle of the picture unless you change it. Open **Pictures → Library**, choose the picture, press **Click point** and click the place.
- **Defaults for all boxes** are under **Settings → Defaults for boxes**. A box you changed keeps its own value; **↺** beside it goes back to the settings.
- When "not seen", "error" or "no value" is not joined, it counts as an error: the picture is kept under **Unknown** and the function fails. Any other end without a wire means that the function has worked.
- There is one mouse. When several pictures are seen, the upper one is dealt with first.

### Several conditions

`$a > $b && $a < $c || $a > $b && $a != $b`

- Signs: `>` `<` `>=` `<=` `==` `!=`, joined with `&&` (and) and `||` (or), grouped with `( )`. `&&` comes before `||`.
- What cannot change the result any more is not worked out, as in a program. An empty variable in a part that counts is an error and never 0.
- In the box **Condition** use the field **Several conditions**. While it is empty the single comparison counts.

### Loops

- Join the work to **each time**. When that way ends it comes back to the loop by itself; no wire back is needed. **Done** runs when the loop is over.
- **While a condition is true**: looked at before every round. When it is still true after **Loop at most** rounds, that is an error; 100 at first, set at the box or in **Settings**.
- **Count**: from, to, step. A negative step counts down. The numbers are settled when the loop begins.
- **Every key of a component**: writes one key into the variable, such as `$id`. Only on the page Run.
- The last two can have a condition as well, to end early.
- **At least once**: the condition is not looked at before the first round.
- **After an error go on with the next**: one bad round does not stop the others. As many errors in a row as set on the page Run still do.
- **Endless loop**: the condition stays written but is not looked at. Rows begin again with the first one. It ends only with Stop, an error, or the minutes and actions of the page Run.

### Variables, inputs and outputs

- Names inside a function have no `$`, for example `teams`. Every call has its own, they never overwrite each other and are not shown under Run or Tables.
- **Purple** dots and wires carry pictures, numbers and texts. The other wires say what comes next.
- **From a function to Run**: drop an **Output** box into the function, name it, and pull a wire to it from the purple dot of the box that has the value, such as Scan data. On Run the call then has one more purple dot on its right. Pull it to an **Output** box of Run and write `$teams` or `@B2` there, or plug it straight into the input of another function.
- **Into a function**: drop an **Input** box, name it, and pull its purple dot to where it is needed. The call gets one more dot on its left; plug an **Input** box of Run into it. When nothing is plugged in, the usual value is used.
- Short cut: **may be changed by the call** at a picture or value makes the Input box for you. Wires can be pulled from both ends.
- A function that failed or was skipped hands out nothing, so the old value stays. A purple wire that nothing has come over yet is an error, never 0.
- Functions may call each other, but never in a circle.

### Boxes with several ports

- Ports are worked through by name, smaller in ASCII first: `10` before `2`, capitals before small letters. Use `01`, `02`, `03`.
- **One into many**: the next way starts when the one before has ended. When a way fails, those behind it do not run.
- **Many into one**: whatever arrives runs what follows with its value. **Wait for all ports** waits until everything is there and then runs it once.
  - Every port has a field **Wait (s)**: a number, a variable such as `$a1`, a cell `@B2`, or a calculation such as `60*2`. Empty means no waiting.
  - The ports count **at the same time**: 4, 10 and 6 seconds take 10 in all. A port with a wire counts from the end of its way, one without a wire from the moment this box is reached.
  - Without **Wait for all ports**, the one that is over first goes on first.
  - The small bar shows how many seconds are left at each port.

### Skip if not seen

1. Drop one **Skip** box and pull its dashed wire to every box whose picture may be missing, or tick them in the list.
2. Set **Wait at most**; it counts for all of them.
3. In a function, choose whether **the whole function** or **only that box** is skipped. On Run, point it at calls: when any picture inside is not seen, that call is skipped and main goes on.

Only a picture that is not seen is skipped. A lost window, an unreadable number or a press without effect stays an error. A box whose own **not seen** or **error** is joined follows that wire. The newest skipped picture is under **Unknown**.

### Watches

A watch works like an interrupt: when it sees its picture it steps in, and the rest waits. Press **Inputs and outputs** and choose the kind **Watch**. Then choose what follows: go on where main was, start main again, switch this watch off, or stop everything. A watch does nothing until main switches it on.

## 4. Run

![The page Run](screenshots/run_en.png)

1. Drag your functions into the diagram and join them. Put watches first.
2. Join inputs and outputs at the purple dots, or click a box and fill them in: `$teams` or a cell `@B2`.
3. Choose **Once, then stop** or **Endless**. Endless ends when you stop it, at a box that says so, or after the number of errors in a row that you wrote.
4. **Check** names what is missing; **Go to it** beside an error opens its box. **Run only this box** tries one function.
5. Start it.

**Several mains.** Every main has its own diagram and way of running. Press the button with its name at the top of the page to choose another one.

**The window for functions and mains.** A button with **▾** opens a window with a search field and a list that scrolls.

- Typing searches at once; capitals and accents do not matter, and `_` is a space. ↑ and ↓ move.
- **Used last** is on top. Beside a function stand its number of boxes and the mains that use it; one that nobody uses is pale.
- **Double click**, Enter or **Choose** takes one. A single click only marks a line. A click elsewhere or Esc does not close the window; only **✕** does.
- With more than 5 functions, the left side of the diagram of main keeps the 5 used last; the others are under **Other function…**.

- **Try something without joining everything again**: press **Duplicate** and change the copy. The first main stays as it is. **New main** gives an empty one.
- **Run** starts only the chosen main. Two mains never run at once, because there is one mouse. During a run another one cannot be chosen.
- Functions, pictures, tables and `$variables` are shared. A function changed on the page Teach changes for every main that calls it; to try a change of its own, duplicate the function too and call the copy.
- **Delete tab** removes only the diagram of that tab. The last tab stays.

## 5. Teach how to open a program

1. On the tab **Windows** choose the icon for the window to open. A program with a launcher needs two windows: the launcher and the program itself. Mark the start button, the button that leads inside, and something that is there only inside.
2. Press the button for the sample function "Open program". It makes three joined boxes: already inside? → open the icon → click the buttons in parallel until inside.
3. Choose a picture wherever one is missing. Change or delete any box you like.
4. Call the function on the page **Run**. If Windows asks for permission, answer it yourself.

## 6. Unknown pictures

![The tab Unknown](screenshots/teach_unknown_en.png)

Every error keeps its picture with the function, the box and the reason. Choose one, then:

- **Teach this box more**: what it waits for is on the picture but looks different.
- **Make a new box in the function**: mark something; the new box is joined to the one that failed.
- **Put it into a watch**: for things that show up at any time, such as offers.

## 7. Tables

The page has three tabs: **Tables** for the data, **Components** for data of the same kind for many keys, and **Global variables** to look after all variables.

- `$food` is a global variable. The newest value replaces the one before and stays when the application is closed.
- `@B2` is column B, row 2; `@Store@B2` is a cell of the table "Store". With several tables the name is needed. Capital and small letters are the same: `@b2` is `@B2`.
- Cells hold numbers, texts, variables or formulas: `$food + $wood`, `@B2 - 500K`, `SUM(@B2:@B5)`, `MIN(...)`, `MAX(...)`. Write `=` in front of plain arithmetic: `=2*3`.
- **Set a variable in a cell**: type `$set_level = @A1` into B1. B1 shows only `set_level`, and `$set_level` is always the number that A1 holds now. `$set_level = 25` works too. Click the cell to see the whole line and the value.
- A **constant** is a number with `$` in front: `$90`, `$1.5`, `$5M`. Type `$limit = $90` into a cell, or let a box **Assign** write `$90` into `$limit`. Then `$limit` is 90 and locked.
  - When something else writes into `$limit`, **Check** reports it and nothing starts. Two different numbers for one constant are an error too.
  - `$limit = 90` is an ordinary variable. `$limit = $90 + $b` is only a calculation and locks nothing.
  - It works inside functions as well: a box **Assign** that writes `$90` into `limit` makes a constant of that function.
  - `$90` stands only on the right. The name of a variable begins with a letter.
- **Find in all tables** (Ctrl+F): type the name of a variable, a formula or a value. Enter goes from cell to cell, where it can be changed or cleared.
- **New tables** have 12 columns and 30 rows; change this in the **Settings**.
- **Copy and paste as in Excel**: drag over a block, then Ctrl+C, Ctrl+X, Ctrl+V, Delete, Ctrl+Z, Ctrl+Y, or the right mouse button. Works to and from Excel and Google Sheets.
  - The table grows when more is pasted than fits, up to 60 columns and 500 rows. One copied cell fills everything that is chosen.
  - In a copied formula the cells move along: `@A1 * 10` one line lower is `@A2 * 10`. Cut and paste leaves it as it is. For a cell that shall stay the same use a variable: `$level = @A1`.
  - Tables cannot be edited while a run is going on.
- **Join texts** with `&`: `"team" & $n`.
- Main cannot write a variable that a cell sets, so that no two places change the same one. Main can still write into A1.
- A variable or cell without a value is **empty**, not 0.

### Components

A component keeps the same fields for many keys, for example one line for each account. It is made and filled on the tab **Components** of the page **Tables**.

![The tab Components](screenshots/tables_components_en.png)

1. Press **New component** and give a name, a **key field** that tells the entries apart, such as `id`, and at least one further field. **▲ ▼** change the order. One line takes several names: `go, run` or `team{1-3}`. The outputs of a function can be taken over.
2. Type a key into the last line to add one, or press **Take from the list**. Copy and paste work with Excel, Ctrl+Z takes back.
3. **Edit fields** renames, adds, removes or reorders them. Another name is followed everywhere. A field that is used cannot be removed.

| You write | It means |
|---|---|
| `$farm[1001].go` | the field `go` of the key 1001 |
| `$farm["farm 1"].go` | a key with a space stands in quotes |
| `$farm[$id].go` | the key is what `$id` holds now |
| `COUNT($farm)` | how many keys there are |
| `$farm[1001]` | an error: the field is missing |
| `$farm` | only alone in a cell, or in a box **Loop** |

- **A component never has the name of a variable**, and the other way round.
- **A quick look**: type `$farm` into a cell and click it. A double click on a value puts that value into the cell.
- **Put into the table**: choose the first cell, press the button and choose keys **one by one**, a range **from … to …** (in the order of the lines) or **all of them**. The fields come in their order. Tick **With the key** and **With the names of the fields** if you like. The cells follow the component; tick **Only the values of now** when they shall not. Keys that are added later have to be put there again.
- **Main writes**: put `$farm[$id].go` into **Write into**. In a box **Call a function**, **Write a whole entry** sends every output to the field with its name. An output called `id` is written into `$id` first. When the key could not be read, that is an error and the old entry stays as it is.
- **A key that is not there** is an error and nothing is written, since it may have been misread. **Add new keys by itself** changes that.
- **One after the other**: the box **Loop**, **Every key of a component**.
- Functions do not use components directly: main reads the value and hands it to an input.

### Looking after variables

![The tab Global variables](screenshots/tables_variables_en.png)

The three lists work alike: type into the search field, click a heading to sort, double click a line to rename. When a name is taken, a message says so and nothing changes. Names cannot be changed during a run.

| List | Where | Renaming changes |
|---|---|---|
| Global variables | **Tables → Global variables** | all cells and all mains; the value stays |
| Those of the open main | **Run → Variables of this main**, next to the log | the same, since all mains share them |
| Those of a function | **Teach → Variables of the function** | all boxes of the function and all calls |

- The column **Kind** says whether a variable is a constant, a component, set in a cell, written by main or never set.
- Variables that nothing uses are pale and at the end. Only these can be deleted. **Hide unused ones** makes the list shorter.
- **Go to the cell** shows the cell that sets the variable.
- To set a value by hand, type `$level = 25` into a cell. To let main begin with a number, put a box **Assign** `$count = 0` first.
- **Last value** inside a function is that of its last run; it is gone when the application is closed.

## 8. While it runs

- **Two pictures** show why something is recognized or not: on the left what you **taught**, on the right the most similar place that is **seen now**, with how alike they are and the reason in words.

  ![The two pictures](screenshots/run_sight_en.png)

  | What you see | What helps |
  |---|---|
  | The right button, a few % missing, the next similar place far below | **Lower to …%** |
  | The right button, much missing, or another place nearly as similar | **Learn this too** |
  | "It is in another place of the window" | **Look everywhere** |
  | Two quite different pictures | That screen is not there yet, or the frame was wrong: draw it again in the **Library** |

  - The strong button is what the application suggests. A change concerns only this picture and works during a run; the box that waits gets its full time again.
  - **Open it before a run**: press **Open panel** on the page **Run** and drag it to where you want it. It is there before, during and after a run, and again when the application is opened the next time. While it is open the button is called **Close panel**; it or **✕** on the panel closes it, and a run goes on.
  - It may be dragged past the edge of the screen. When it is out of sight altogether, **Close panel** and **Open panel** bring it back.
  - When it was not opened, a run shows it by itself next to the window at work, and always on top of other windows. **Drag it** by an empty spot to any place, also onto the window that is read or to a second screen: it stays there, in later runs as well. **⌖** lets it find its place by itself again, **▴** folds the pictures away.
  - Beside a full screen there is only the small bar at first. Drag it to where you want it, and both pictures show up there.
  - Where it lies on the window that is read, it gets into the picture as well. If it covers something that is looked for or pressed, drag it away: the picture in the panel can otherwise be taken for the real thing, and a press beneath it is refused with *Another window covers the button*.
  - A line says what is waited for and counts the seconds down, for example *Looking for “Search”: gives up in 12 s*. After an error it says where and why.
  - A box with several pictures shows the closest one; **◂ ▸** turns to the others.
  - When a run ends with an error, both pictures stay in the red frame, and the buttons work there too.
- **Errors** show up in a red frame at the top right of the application and stay until you press **✕**. The rest of the window can still be used meanwhile, and the frame can be dragged aside. The same error again is counted, as `×3`. **Copy** takes the text along.
- When a run ends with an error, the frame is still there when you come back. Small errors during a run are only in the log.
- A small bar next to the window at work names the box at work and has a **Stop** button. **Emergency stop** at the top right always works.
- **Go on while I use other windows**: a window may be covered but not minimized. For each action it comes to the front for about a second, then your window returns. First press **Test the view behind** on the tab **Windows**.
- **Copy the log** to send it to someone who helps you. It holds no paths, window titles or pictures.
- The application never types, so it cannot enter passwords. Watch the first runs.
- The publisher may forbid automatic clicks and may ban the account. Use one that you can afford to lose. See [limitations](limitations.md).

## 9. Delete old data

**Settings → Delete old data** removes pictures, rules, runners, tables and readings of the versions before the functions. It says how much there is and asks first; it cannot be undone. The icon, the chosen windows, the list and settings stay.
