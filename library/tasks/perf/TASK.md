# Task: make activity.py fast without changing its output

`activity.py` prints an activity report from a users file and an events file. Its output is correct,
but it is far too slow on real-sized exports. Make it fast.

    python3 activity.py USERS.csv EVENTS.csv [--top N]

Files here:
- `activity.py`: the program (correct but slow).
- `FORMAT.md`: the input rules and the exact report layout.
- `sample/users.csv`, `sample/events.csv`, `sample/expected.txt`: a small input and its exact output.
- `gen_data.py`: generates bigger inputs: `python3 gen_data.py --size small|medium|large [--seed N] [--out DIR]`
  (default output dir `data/<size>`).

Requirements:
1. **The output must stay byte-identical** to what the current program prints, for **any** valid input,
   not just the sample: same lines, same order, same tie-breaking, same number formatting and rounding,
   same handling of invalid rows, duplicates, unicode and empty files. Your program will be checked
   against the original on hidden inputs, including edge cases (empty files, ties, unicode text,
   duplicate ids, messy CSV) and generated files with other seeds.
2. Keep the command-line interface: `python3 activity.py USERS.csv EVENTS.csv [--top N]`, report on stdout.
3. Python 3 standard library only; a single process is fine.
4. **Speed target:** on this machine, the large input (`python3 gen_data.py --size large`, any seed) must be
   processed in **under 1 second** (wall time for the whole command). The original takes about 2 minutes on
   it; `--size medium` takes the original a few seconds. Partial credit for 10x and 30x speed-ups, but only
   if the output is still identical.

Tip: before changing anything, save the original program (e.g. `cp activity.py activity_orig.py`) and its
outputs for several generated inputs (different sizes and seeds), and compare your version's output with
`cmp` after every change. Profile to find where the time goes (`python3 -m cProfile -s cumtime ...`);
there is more than one slow spot.
