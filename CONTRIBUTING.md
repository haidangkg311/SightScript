# Contributing

Bug reports, translations and changes are welcome.

## Report a problem

Say what you did, what you expected and what happened. On the page **Run**, **Copy the log** gives a text without paths, window titles or pictures. Never attach passwords, or pictures with private data.

## Change something

1. Python 3.12. `scripts/bootstrap_linux.sh` on Linux, `scripts\bootstrap_windows.ps1` on Windows.
2. Read [architecture](docs/architecture.md) and [limitations](docs/limitations.md).
3. `python scripts/regression.py` has to pass: lint, types and all tests.
4. Every text of the interface is needed in both files `i18n/en.json` and `i18n/vi.json`.
5. Say in your request what you tested on real Windows. Tests here use a pretend program and prove nothing about a real one.

Everybody may open a pull request. Only the owner merges, after reading every line, because SightScript may run with administrator rights. No tests run by themselves for a pull request, so write down the result of step 3.

## Rights to what you contribute

You keep the copyright to your contribution. By opening a pull request you agree to this:

- Your contribution is published under the license of this project, the [PolyForm Noncommercial License 1.0.0](LICENSE).
- You also give Thai Hai Dang a permanent, irrevocable, worldwide, non-exclusive right, free of charge, to use, change, publish, sublicense and sell your contribution under any other terms, commercial ones included. This covers patents of yours that the contribution would infringe.
- You wrote the contribution yourself, or have the right to give it under these terms. Say so if parts come from others, and under which license.

## What is not accepted

SightScript works visibly, with the ordinary pointer, only when its user starts it. These are not accepted:

- hiding from other programs, or imitating the behaviour of a person
- reading or changing the memory of another program, hooks, injected code, drivers for input
- going around logins, captchas or permissions
- typing or keeping passwords
- ready-made scripts, pictures or artwork of a particular game or product
