# Tally language specification

Tally is a small dynamically typed scripting language. A Tally program is a UTF-8 text file. The
interpreter is run as

    python3 tally.py program.tl

It parses the **whole** file first. If there is a syntax error, nothing is executed (see section 10).
Otherwise it executes the statements from top to bottom. `input()` reads from standard input.

Exit codes: `0` program finished normally, `1` runtime error, `2` syntax error. If `tally.py` is started
without exactly one argument, or the file cannot be read, print `usage: python3 tally.py FILE` to stderr
and exit 2.

---------------------------------------------------------------------------------------------------

## 1. Lexical structure

- **Whitespace** (spaces, tabs, `\r`, newlines) separates tokens and is otherwise ignored. Newlines do
  **not** end statements; semicolons do. Lines are numbered from 1 (line N = after N-1 `\n` characters).
- **Comments** start with `#` and run to the end of the line (`#` inside a string is not a comment).
- **Identifiers**: `[A-Za-z_][A-Za-z0-9_]*`, case-sensitive.
- **Keywords** (cannot be used as identifiers):
  `let fn return if elif else while for in break continue true false nil and or not`
- **Integer literals**: one or more digits `0-9` (decimal; leading zeros allowed, `007` is 7).
- **Float literals**: digits `.` digits, both parts required: `3.14`, `0.5`, `10.0`. No exponent form.
  (`1.` and `.5` are not floats; `.` is not a valid character on its own -> syntax error.)
  There are no negative literals: `-5` is unary minus applied to `5`.
- **String literals**: enclosed in double quotes `"..."`, on a single line. Escapes:
  `\n` newline, `\t` tab, `\"` double quote, `\\` backslash. Any other character after `\` is a syntax
  error. A newline or end of file before the closing quote is a syntax error.
- **Operators and punctuation**:
  `+ - * / // % == != < <= > >= = ( ) [ ] { } , : ;`
  (The lexer takes the longest match: `//` is one token, `<=` is one token.)
- Any other character (e.g. `@`, `$`, `'`, `.`, `!` not followed by `=`) is a syntax error.

## 2. Values and types

| type       | examples                      | `type(x)`    |
|------------|-------------------------------|--------------|
| integer    | `0`, `42`, `-7`, huge values  | `"int"`      |
| float      | `3.5`, `2.0`                  | `"float"`    |
| string     | `"hi\n"`                      | `"string"`   |
| boolean    | `true`, `false`               | `"bool"`     |
| nil        | `nil`                         | `"nil"`      |
| list       | `[1, "a", [2]]`               | `"list"`     |
| map        | `{"a": 1, 2: "two"}`          | `"map"`      |
| function   | user functions and builtins   | `"function"` |

- Integers have **arbitrary precision** (tests use integers up to a few hundred digits).
- Floats are IEEE-754 doubles.
- Booleans are **not** numbers: `true + 1` is a runtime error and `true == 1` is `false`.
- Strings are immutable sequences of characters (Unicode code points).
- Lists and maps are **mutable reference values**: assigning a list to another variable or passing
  it to a function does not copy it. `let a = [1]; let b = a; push(b, 2); print(a);` prints `[1, 2]`.
- Map keys must be **strings or integers** (not floats, booleans, nil, lists, maps or functions).
  `1` and `"1"` are different keys. A map remembers **insertion order**: a new key goes to the end;
  assigning to an existing key keeps its position.
- **Truthiness** (used by `if`, `elif`, `while`, `and`, `or`, `not`): only `false` and `nil` are
  falsy. Everything else is truthy, including `0`, `0.0`, `""`, `[]` and `{}`.

## 3. Program structure and statements

A program is a sequence of statements. Grammar (`*` = zero or more, `?` = optional):

    program    := statement*
    statement  := letStmt | fnDecl | ifStmt | whileStmt | forStmt | block
                | returnStmt | breakStmt | continueStmt | assignStmt | exprStmt
    letStmt    := "let" IDENT "=" expression ";"
    fnDecl     := "fn" IDENT "(" params? ")" block
    params     := IDENT ("," IDENT)*
    ifStmt     := "if" expression block ("elif" expression block)* ("else" block)?
    whileStmt  := "while" expression block
    forStmt    := "for" IDENT "in" expression block
    block      := "{" statement* "}"
    returnStmt := "return" expression? ";"
    breakStmt  := "break" ";"
    continueStmt := "continue" ";"
    assignStmt := target "=" expression ";"        target := IDENT | postfix "[" expression "]"
    exprStmt   := expression ";"

- Conditions need no parentheses: `if x > 1 { ... }`, `while i < 10 { ... }`.
- Braces are always required around bodies. There is no `;` after a `}`.
- A statement that starts with `{` is a block (never a map literal).
- A statement that starts with `fn` followed by an identifier is a function declaration; `fn` followed
  by `(` starts an expression statement (an anonymous function expression).
- Assignment is a statement, not an expression: `x = y = 1;` is a syntax error. The left side of `=`
  must be a variable name or an index expression (`a[i]`, `m["k"]`, `grid[r][c]`); anything else
  (`1 = 2;`, `f() = 3;`, `(x) = 1;`) is a syntax error "invalid assignment target".
- There are no compound assignment operators (`+=` is a syntax error).
- Trailing commas are not allowed in lists, maps, argument lists or parameter lists.

## 4. Variables and scope

- `let name = expr;` declares a new variable in the **current scope**. The initializer is evaluated
  **before** the new variable exists, so `let x = x + 1;` in an inner scope reads the outer `x`.
- Declaring a name that is already declared **in the same scope** (by `let`, a function declaration, a
  parameter or a loop variable) is a runtime error `variable 'NAME' already declared`.
  Declaring a name that exists in an outer scope is allowed and **shadows** it.
- `name = expr;` assigns to the nearest enclosing scope that declares `name`. Reading or assigning a
  name that is not declared in any enclosing scope is a runtime error `undefined variable 'NAME'`.
- **Every block creates a new scope**: the bodies of `if`/`elif`/`else`, `while` (a fresh scope for
  each iteration), `for` (a fresh scope for each iteration), function bodies, and plain `{ ... }`
  blocks. The top level of the program is the global scope.
- The loop variable of `for` is declared in that iteration's body scope (so `let i = ...;` directly
  inside `for i in ... { }` is an "already declared" error). Function parameters are declared in the
  function body's scope in the same way.
- Builtin functions live in a scope outside the global scope, so a program may shadow them
  (`let len = 3;` at the top level is allowed).

## 5. Expressions and operators

Precedence, from **lowest** to **highest**:

| level | operators                         | associativity          |
|-------|-----------------------------------|------------------------|
| 1     | `or`                              | left                   |
| 2     | `and`                             | left                   |
| 3     | `not` (unary)                     | prefix                 |
| 4     | `== != < <= > >=`                 | **none** (no chaining) |
| 5     | `+ -`                             | left                   |
| 6     | `* / // %`                        | left                   |
| 7     | `-` (unary minus)                 | prefix                 |
| 8     | call `f(args)`, index `a[i]`      | left (postfix)         |

Primary expressions: literals, identifiers, `( expression )`, list literals `[e1, e2, ...]`, map
literals `{k1: v1, k2: v2, ...}` (keys are arbitrary expressions that must evaluate to a string or an
integer), and anonymous functions `fn (params) { ... }`.

So `not a == b` means `not (a == b)`, `-2 * 3` means `(-2) * 3`, `- x[0]` means `-(x[0])`, and
`a or b and c` means `a or (b and c)`.

**Comparison chaining is not allowed**: `a < b < c`, `a == b == c`, `a < b == c` are syntax errors
("comparison operators cannot be chained"), reported at the second comparison operator. Use
parentheses if you really mean it: `(a < b) == c` is fine.

**Evaluation order**: operands left to right; call arguments left to right (the function expression
first); for `target[i] = v` the target object, then the index, then the value.

### Arithmetic (`+ - * / // %`)

- int op int -> int, except `/` which always gives a float (`6 / 3` is `2.0`, `7 / 2` is `3.5`).
- If either operand is a float (and the other is an int or float), the result is a float.
- `//` is **floor division**: rounds toward negative infinity. `7 // 2` is `3`, `-7 // 2` is `-4`,
  `7 // -2` is `-4`, `-7.5 // 2` is `-4.0`.
- `%` is the matching modulo: `a % b == a - (a // b) * b`, so the result has the **sign of the
  divisor**: `7 % 3` is `1`, `-7 % 3` is `2`, `7 % -3` is `-2`, `-7 % -3` is `-1`, `5.5 % 2` is `1.5`.
- `/`, `//` or `%` with a zero divisor (`0` or `0.0`) is a runtime error `division by zero`.
- `+` also works on two strings (concatenation) and two lists (a **new** list with the elements of both).
- Every other combination (including any boolean, nil, `"a" + 1`, `"ab" * 2`, `[1] - [1]`) is a runtime
  error `cannot apply 'OP' to TYPE1 and TYPE2`, e.g. `cannot apply '+' to string and int` (type names
  as returned by `type()`, left operand first).
- Unary `-` works on int and float; otherwise runtime error `cannot apply '-' to TYPE`.

### Comparison

- `<  <=  >  >=` compare two numbers (int/float mixed is fine) or two strings (lexicographic by
  character code point, `"Z" < "a"`, `"ab" < "abc"`). Any other combination is a runtime error
  `cannot apply 'OP' to TYPE1 and TYPE2`.
- `==` and `!=` work on any two values and never fail:
  - an int and a float are compared by numeric value (`1 == 1.0` is `true`);
  - otherwise values of different types are never equal (`true == 1`, `"1" == 1`, `nil == false` are
    all `false`);
  - strings by content; lists are equal if they have the same length and pairwise equal elements
    (recursively, using these rules: `[true] == [1]` is `false`); maps are equal if they have the same
    set of keys and equal values for every key (order does not matter);
  - functions are equal only to themselves.

### Logic

- `a and b`: evaluates `a`; if it is falsy the result is `a` (and `b` is **not** evaluated), otherwise
  the result is `b`.
- `a or b`: evaluates `a`; if it is truthy the result is `a` (and `b` is **not** evaluated), otherwise
  the result is `b`.
- `not a` gives `true` if `a` is falsy, otherwise `false`.
- So `nil or "default"` is `"default"`, `0 and 5` is `5`, `false and undefined_name` is `false` (no error).

### Indexing

- `list[i]` and `string[i]`: `i` must be an int (else runtime error `index must be an int, got TYPE`)
  with `0 <= i < length` (else runtime error `index I out of range for length L`, e.g.
  `index 5 out of range for length 3`). **Negative indices are out of range.** Indexing a string gives a
  one-character string.
- `map[k]`: `k` must be a string or int (else runtime error `invalid map key type: TYPE`); a missing key
  is a runtime error `key not found: K` where K is the key as `print` shows it inside a list
  (`key not found: "b"`, `key not found: 3`).
- Indexing any other type is a runtime error `cannot index TYPE`.
- Index assignment `list[i] = v` replaces an element (same index rules; it cannot append),
  `map[k] = v` inserts or updates. Index assignment on any other type (including strings) is a runtime
  error `cannot assign to index of TYPE`.

## 6. Control flow

- `if c1 { } elif c2 { } else { }`: the first branch whose condition is truthy runs.
- `while c { }`: repeats while `c` is truthy.
- `for x in EXPR { }` where EXPR evaluates to:
  - a **list**: its elements in order;
  - a **string**: its characters in order (one-character strings);
  - a **map**: its **keys** in insertion order.
  The loop iterates over a **snapshot** taken when the loop starts: changing the list/map inside the
  loop does not change which values the loop visits. Any other type is a runtime error
  `cannot iterate over TYPE`.
- `break` leaves the innermost enclosing loop; `continue` jumps to the next iteration of the innermost
  enclosing loop. `break`/`continue` outside any loop is a syntax error (a function body starts a new
  context: a `break` inside a function that is itself inside a loop, but not inside a loop within that
  function, is a syntax error).
- `return expr;` / `return;` leaves the current function with that value (`nil` if omitted). `return`
  outside any function is a syntax error.

## 7. Functions

- `fn name(a, b) { ... }` creates a function and declares `name` in the current scope (exactly like
  `let name = fn (a, b) { ... };` except that the function's name is `name`). The declaration happens
  when the statement executes, but the body looks names up when it runs, so recursion and mutual
  recursion between functions declared earlier in the program work.
- `fn (a, b) { ... }` is an anonymous function expression; its name is `anonymous`.
- Functions are first-class values: they can be stored in variables, lists and maps, passed as
  arguments and returned.
- **Closures**: a function captures the scope it was created in (by reference, not by copying values).
  Changes it makes to captured variables persist between calls and are visible to other closures that
  share the scope. Because each `for` iteration has a fresh scope, functions created in different
  iterations capture different loop variables.
- Calling a function with the wrong number of arguments is a runtime error
  `wrong number of arguments: NAME expects N, got M` (NAME = the function's name, or `anonymous`).
- Calling a value that is not a function is a runtime error `cannot call TYPE`.
- A function that ends without `return` returns `nil`.
- Recursion must work to a depth of **at least 5000** nested Tally calls (tests do this).
- Duplicate parameter names (`fn f(a, a)`) are a syntax error.

## 8. Printing and string conversion

`print` and `str` use this representation:

- int: decimal digits with a leading `-` if negative (`-42`, `123456789012345678901234567890`).
- float: exactly what Python's `repr()` gives for that float: `3.5`, `2.0`, `0.1`,
  `0.30000000000000004`, `-0.5`, `1e+16`, `1e-05`.
- `true`, `false`, `nil`.
- string at top level: the characters themselves, no quotes.
- string **inside a list or map**: in double quotes, with `\` written as `\\`, `"` as `\"`,
  newline as `\n` and tab as `\t`.
- list: `[` elements separated by `, ` `]` -> `[1, "a", [2.5, nil], []]`.
- map: `{` `key: value` pairs separated by `, ` in insertion order `}` -> `{"a": 1, 7: [true]}`, `{}`.
- user function: `<fn NAME>` (`<fn anonymous>` for anonymous ones); builtin: `<builtin NAME>`.

(Printing a list or map that contains itself is not tested.)

## 9. Builtin functions

Builtins check their argument count (runtime error `wrong number of arguments: NAME expects N, got M`)
and their argument types. A value of the wrong type is a runtime error `bad argument to NAME: TYPE`
(TYPE = type of the first bad argument, e.g. `bad argument to len: int`).

| builtin           | description |
|-------------------|-------------|
| `print(v1, ...)`  | any number of arguments (also zero); writes them separated by one space, then a newline. Returns `nil`. |
| `len(x)`          | number of characters of a string, elements of a list, or keys of a map. |
| `str(x)`          | the string `print` would write for `x` (`str("a")` is `"a"`, `str([1, "a"])` is `"[1, \"a\"]"`). |
| `int(x)`          | int -> same value; float -> truncated toward zero (`int(-3.7)` is `-3`); string -> after removing leading/trailing whitespace it must be an optional `-` followed by one or more digits `0-9` (`int(" -42 ")` is `-42`), otherwise runtime error `invalid int literal: S` where S is the original string in quotes as inside a list (`invalid int literal: "12x"`). Any other type: `bad argument to int: TYPE`. |
| `type(x)`         | type name as a string (table in section 2). |
| `push(list, v)`   | appends `v` to the list (in place). Returns `nil`. First argument must be a list. |
| `pop(list)`       | removes and returns the last element. Empty list: runtime error `pop from empty list`. |
| `keys(map)`       | a new list of the map's keys in insertion order. |
| `has(map, k)`     | `true` if the map contains key `k`, else `false`. `k` must be a string or int (else `invalid map key type: TYPE`). |
| `range(n)` / `range(a, b)` | a new list of ints `0 .. n-1` / `a .. b-1` (empty if the end is not greater than the start). Arguments must be ints. With 0 or more than 2 arguments: runtime error `wrong number of arguments: range expects 1 or 2, got M`. |
| `input()`         | reads one line from standard input and returns it without the trailing newline; returns `nil` at end of input. |

## 10. Errors

### Runtime errors

A runtime error stops the program. The interpreter writes **exactly one line** to stderr:

    Error on line N: MESSAGE

and exits with code **1**. Everything the program printed before the error must still appear on stdout.
`N` is the line of the expression or statement that failed (tests keep every failing expression on one
line). For an error inside a function, it is the line inside the function body where the error
happened, not the line of the call. `MESSAGE` is one of the messages defined above:

    undefined variable 'NAME'
    variable 'NAME' already declared
    cannot apply 'OP' to TYPE1 and TYPE2
    cannot apply '-' to TYPE
    division by zero
    index must be an int, got TYPE
    index I out of range for length L
    cannot index TYPE
    key not found: K
    invalid map key type: TYPE
    cannot assign to index of TYPE
    cannot iterate over TYPE
    cannot call TYPE
    wrong number of arguments: NAME expects N, got M
    wrong number of arguments: range expects 1 or 2, got M
    bad argument to NAME: TYPE
    invalid int literal: S
    pop from empty list

Example: this program prints `1` to stdout, then `Error on line 3: undefined variable 'y'` to stderr,
and exits 1:

    let x = 1;
    print(x);
    print(x + y);

### Syntax errors

If the file has a syntax error, nothing is executed and nothing is printed to stdout. The interpreter
writes exactly one line to stderr:

    Syntax error on line N: MESSAGE

and exits with code **2**. `N` is the line of the token (or character) where the error is detected:
the first token that cannot continue a valid program. For example, a missing semicolon is detected at
the **next** token:

    let a = 1      # line 1: no semicolon here ...
    let b = 2;     # line 2: ... so the error is "Syntax error on line 2: ..."

Only the prefix `Syntax error on line N:` and the exit code are checked by tests (and each syntax-error
test program contains exactly one error); the message wording is
free. Suggested messages for the listed situations (with the line that must be reported):

| situation                                     | line reported                  | suggested message |
|-----------------------------------------------|--------------------------------|-------------------|
| invalid character                             | the character's line           | `unexpected character '@'` |
| string not closed before newline / EOF        | line where the string starts   | `unterminated string` |
| unknown escape like `\q`                      | the escape's line              | `invalid escape sequence '\q'` |
| chained comparison                            | the second comparison operator | `comparison operators cannot be chained` |
| invalid assignment target                     | the `=` token                  | `invalid assignment target` |
| `break` / `continue` outside a loop           | the keyword                    | `break outside loop` |
| `return` outside a function                   | the keyword                    | `return outside function` |
| duplicate parameter                           | the repeated parameter         | `duplicate parameter 'a'` |
| any other unexpected token                    | that token                     | `unexpected 'X'` / `expected ';' but found 'X'` |
| unexpected end of file                        | the last line of the file      | `unexpected end of file` |
