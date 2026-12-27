# Limitations

## Before you rely on it

- The automatic tests use a pretend program. They say nothing about how well a function works with yours: try it step by step first.
- Automatic clicks may be against the rules of a program or service and may lead to a suspension or ban. Nobody checked any rules for you.
- `scripts/package_windows.ps1` has not run; no executable exists.

## Behaviour to know

- The application knows nothing about other programs. It cannot tell by itself that a button spends something, that a function makes no sense, or that an order was really carried out.
- There is one mouse, so "in parallel" means watching several pictures at once; presses are made one after the other.
- An endless run presses whatever its functions say, also overnight. It asks only before buttons that you marked as spending something.
- Nothing starts by itself: no schedule, no reminders, no background service. Nothing is typed, so it cannot log in.
- To capture a picture, the application brings the window to the front for a moment. Windows may refuse this; then you have to click it. A run can also read a window behind others, but never a minimized one.
- Some programs give a black picture or stand still behind other windows. **Test the view behind** on the tab **Windows** shows what the application sees. If it is black, put the window where nothing covers it, for example on a second screen.
- An action takes the pointer and the focus for about one second. Windows may refuse to bring the window forward or to give the focus back; the run reports both.
- The permission question of Windows when the icon is opened must be answered by you.
- Two open windows with the same program and title are refused, because it is unclear which one is meant. So two copies of one program can be used only when their titles differ.
- With several windows, switch on **Go on while I use other windows**; only one window can be in front. A press that opens another window and changes nothing in its own needs **Then this must be seen** with a picture of the other window, otherwise it counts as "nothing has changed".
- Other window sizes are scaled from the nearest taught one. If a size is not recognized, teach the mark at that size as well.
- Text recognition reads English letters and numbers, one line per area. Accented Vietnamese letters are dropped without a warning; use pictures for such texts.
- A skipped picture may also mean that it was taught badly. Look at **Unknown** now and then.
- "Nothing has changed" after a press is judged by the share of the window that looks different. A moving background can hide a press without effect, and a slow answer can cause a second press. **Then this must be seen** is safer.
- The delay of a box is a fixed time that you set. The application cannot tell whether a program has finished loading; to be sure, let a **Recognize picture** box wait for something that appears last.
- The match value is a similarity, not a probability. The next similar place is looked for only in the window as it is at that moment; another screen may hold something more similar.
- **Update** needs a folder cloned with Git; a packaged executable can only reload.
