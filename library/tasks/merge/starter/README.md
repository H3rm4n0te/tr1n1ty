# merge3

Three-way line merge, output-compatible with `git merge-file -p`. See TASK.md for the specification.

    python3 merge3.py [--diff3] [--ours|--theirs|--union] [-L <label>]... CURRENT BASE OTHER
    python3 run_examples.py      # check against the examples in examples/
