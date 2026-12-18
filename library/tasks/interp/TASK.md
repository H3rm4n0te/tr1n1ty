# Task: an interpreter for the Tally language

Implement `tally.py`, an interpreter for the small scripting language **Tally** that is specified in
`SPEC.md` (read all of it carefully; every detail in it is tested). Python 3 standard library only.

    python3 tally.py program.tl        # program reads standard input through input()

`tally.py` currently is a stub. The finished interpreter must support everything in the spec:
integers of arbitrary size and floats (with the exact print format), strings with escapes, booleans,
nil, lists and maps (indexing, index assignment, insertion order), `let` with block scope and
shadowing, `if/elif/else`, `while`, `for ... in` (lists, strings, map keys, iterating over a snapshot),
`break`/`continue`, functions, closures, recursion **at least 5000 calls deep**, `return`, the operator
precedence table (floor division and modulo for negative numbers, no comparison chaining,
short-circuit `and`/`or` that return operand values), the builtins (`print len str int type push pop
keys has range input`) and the error rules:

- runtime error -> stderr `Error on line N: MESSAGE` with the exact messages from the spec, exit code 1,
  and the output printed before the error stays on stdout;
- syntax error -> nothing executed, stderr `Syntax error on line N: ...`, exit code 2.

The `examples/` folder has sample programs with their expected output; `python3 run_examples.py` runs
them all against your `tally.py` and shows differences. Hidden tests are many more programs of the same
kind (each one must produce exactly the expected stdout, exit code and error line), so test the edge
cases from the spec yourself as well: write extra example programs, `.out` files, and run them.
Each test program runs with a time limit of a few seconds, so the interpreter must not be extremely slow
(a straightforward tree-walking interpreter is fast enough).

Work in the current directory; keep the interpreter in `tally.py` (you may add more `.py` modules next
to it if you like).
