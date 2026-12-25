# club

The software of a tennis club. A member is a dict with id, first, last, email and city.

- `audit.py` and `desk.py` are read by our staff only. Everything else reaches members, partner clubs, the public or an outside company (the letters are printed by one).
- Other systems call the functions in `club/`. Keep their names and arguments.
- Standard library only, Python 3.9 or newer. Code in `club/` never prints and never reads the clock: dates come in as text like 2027-05-01.
- Test: `python3 -B -m unittest discover -s tests`. Lint: `python3 scripts/lint.py`.
