#!/usr/bin/env python3
"""Reference interpreter for the Tally language (see SPEC.md)."""
import sys
import threading


class TallySyntaxError(Exception):
    def __init__(self, line, msg):
        super().__init__(msg)
        self.line, self.msg = line, msg


class TallyRuntimeError(Exception):
    def __init__(self, line, msg):
        super().__init__(msg)
        self.line, self.msg = line, msg


# ---------------------------------------------------------------- lexer
KEYWORDS = {"let", "fn", "return", "if", "elif", "else", "while", "for", "in", "break", "continue",
            "true", "false", "nil", "and", "or", "not"}
TWO = {"//", "==", "!=", "<=", ">="}
ONE = set("+-*/%<>=()[]{},:;")
ESC = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}


def lex(src):
    toks, i, line, n = [], 0, 1, len(src)
    while i < n:
        c = src[i]
        if c == "\n":
            line += 1; i += 1
        elif c in " \t\r":
            i += 1
        elif c == "#":
            while i < n and src[i] != "\n":
                i += 1
        elif c.isascii() and c.isdigit():
            j = i
            while j < n and src[j].isascii() and src[j].isdigit():
                j += 1
            if j + 1 < n and src[j] == "." and src[j + 1].isascii() and src[j + 1].isdigit():
                j += 1
                while j < n and src[j].isascii() and src[j].isdigit():
                    j += 1
                toks.append(("float", float(src[i:j]), line))
            else:
                toks.append(("int", int(src[i:j]), line))
            i = j
        elif c.isascii() and (c.isalpha() or c == "_"):
            j = i
            while j < n and src[j].isascii() and (src[j].isalnum() or src[j] == "_"):
                j += 1
            w = src[i:j]
            toks.append(("kw" if w in KEYWORDS else "id", w, line))
            i = j
        elif c == '"':
            j, buf = i + 1, []
            while True:
                if j >= n or src[j] == "\n":
                    raise TallySyntaxError(line, "unterminated string")
                ch = src[j]
                if ch == '"':
                    break
                if ch == "\\":
                    if j + 1 >= n or src[j + 1] == "\n":
                        raise TallySyntaxError(line, "unterminated string")
                    e = src[j + 1]
                    if e not in ESC:
                        raise TallySyntaxError(line, f"invalid escape sequence '\\{e}'")
                    buf.append(ESC[e]); j += 2
                else:
                    buf.append(ch); j += 1
            toks.append(("str", "".join(buf), line))
            i = j + 1
        elif src[i:i + 2] in TWO:
            toks.append(("op", src[i:i + 2], line)); i += 2
        elif c in ONE:
            toks.append(("op", c, line)); i += 1
        else:
            raise TallySyntaxError(line, f"unexpected character '{c}'")
    toks.append(("eof", None, line))
    return toks


# ---------------------------------------------------------------- parser
COMPARE = {"==", "!=", "<", "<=", ">", ">="}


class Parser:
    def __init__(self, toks):
        self.t, self.p = toks, 0
        self.loop_depth, self.fn_depth = 0, 0

    def peek(self, k=0):
        return self.t[min(self.p + k, len(self.t) - 1)]

    def at(self, kind, val=None):
        t = self.peek()
        return t[0] == kind and (val is None or t[1] == val)

    def at_op(self, v):
        return self.at("op", v)

    def at_kw(self, v):
        return self.at("kw", v)

    def advance(self):
        t = self.t[self.p]
        self.p += 1
        return t

    def fail(self, expected=None):
        t = self.peek()
        if t[0] == "eof":
            raise TallySyntaxError(t[2], "unexpected end of file")
        shown = t[1] if t[0] != "str" else '"' + t[1] + '"'
        if expected:
            raise TallySyntaxError(t[2], f"expected '{expected}' but found '{shown}'")
        raise TallySyntaxError(t[2], f"unexpected '{shown}'")

    def expect_op(self, v):
        if not self.at_op(v):
            self.fail(v)
        return self.advance()

    def expect_id(self):
        if not self.at("id"):
            self.fail("identifier")
        return self.advance()

    def program(self):
        out = []
        while not self.at("eof"):
            out.append(self.statement())
        return out

    def block(self):
        self.expect_op("{")
        out = []
        while not self.at_op("}"):
            if self.at("eof"):
                self.fail()
            out.append(self.statement())
        self.advance()
        return out

    def statement(self):
        t = self.peek()
        line = t[2]
        if t[0] == "kw":
            k = t[1]
            if k == "let":
                self.advance()
                name = self.expect_id()[1]
                self.expect_op("=")
                e = self.expression()
                self.expect_op(";")
                return ("let", line, name, e)
            if k == "fn" and self.peek(1)[0] == "id":
                self.advance()
                name = self.advance()[1]
                return ("let", line, name, self.function_rest(name, line))
            if k == "if":
                self.advance()
                branches = [(self.expression(), self.block())]
                other = None
                while self.at_kw("elif"):
                    self.advance()
                    branches.append((self.expression(), self.block()))
                if self.at_kw("else"):
                    self.advance()
                    other = self.block()
                return ("if", line, branches, other)
            if k == "while":
                self.advance()
                cond = self.expression()
                self.loop_depth += 1
                body = self.block()
                self.loop_depth -= 1
                return ("while", line, cond, body)
            if k == "for":
                self.advance()
                name = self.expect_id()[1]
                if not self.at_kw("in"):
                    self.fail("in")
                self.advance()
                it = self.expression()
                self.loop_depth += 1
                body = self.block()
                self.loop_depth -= 1
                return ("for", line, name, it, body)
            if k in ("break", "continue"):
                if self.loop_depth == 0:
                    raise TallySyntaxError(line, f"{k} outside loop")
                self.advance()
                self.expect_op(";")
                return (k, line)
            if k == "return":
                if self.fn_depth == 0:
                    raise TallySyntaxError(line, "return outside function")
                self.advance()
                e = None
                if not self.at_op(";"):
                    e = self.expression()
                self.expect_op(";")
                return ("return", line, e)
        if t[0] == "op" and t[1] == "{":
            return ("block", line, self.block())
        e = self.expression()
        if self.at_op("="):
            eq = self.advance()
            if e[0] not in ("var", "index"):
                raise TallySyntaxError(eq[2], "invalid assignment target")
            v = self.expression()
            self.expect_op(";")
            return ("assign", eq[2], e, v)
        self.expect_op(";")
        return ("expr", line, e)

    def function_rest(self, name, line):
        self.expect_op("(")
        params = []
        if not self.at_op(")"):
            while True:
                tok = self.expect_id()
                if tok[1] in params:
                    raise TallySyntaxError(tok[2], f"duplicate parameter '{tok[1]}'")
                params.append(tok[1])
                if self.at_op(","):
                    self.advance()
                    continue
                break
        self.expect_op(")")
        saved = self.loop_depth
        self.loop_depth = 0
        self.fn_depth += 1
        body = self.block()
        self.fn_depth -= 1
        self.loop_depth = saved
        return ("fn", line, name, params, body)

    # expressions
    def expression(self):
        return self.or_expr()

    def or_expr(self):
        left = self.and_expr()
        while self.at_kw("or"):
            line = self.advance()[2]
            left = ("or", line, left, self.and_expr())
        return left

    def and_expr(self):
        left = self.not_expr()
        while self.at_kw("and"):
            line = self.advance()[2]
            left = ("and", line, left, self.not_expr())
        return left

    def not_expr(self):
        if self.at_kw("not"):
            line = self.advance()[2]
            return ("not", line, self.not_expr())
        return self.comparison()

    def comparison(self):
        left = self.additive()
        if self.peek()[0] == "op" and self.peek()[1] in COMPARE:
            _, op, line = self.advance()
            left = ("bin", line, op, left, self.additive())
            if self.peek()[0] == "op" and self.peek()[1] in COMPARE:
                raise TallySyntaxError(self.peek()[2], "comparison operators cannot be chained")
        return left

    def additive(self):
        left = self.term()
        while self.peek()[0] == "op" and self.peek()[1] in ("+", "-"):
            _, op, line = self.advance()
            left = ("bin", line, op, left, self.term())
        return left

    def term(self):
        left = self.unary()
        while self.peek()[0] == "op" and self.peek()[1] in ("*", "/", "//", "%"):
            _, op, line = self.advance()
            left = ("bin", line, op, left, self.unary())
        return left

    def unary(self):
        if self.at_op("-"):
            line = self.advance()[2]
            return ("neg", line, self.unary())
        return self.postfix()

    def postfix(self):
        e = self.primary()
        while True:
            if self.at_op("("):
                line = self.advance()[2]
                args = []
                if not self.at_op(")"):
                    args.append(self.expression())
                    while self.at_op(","):
                        self.advance()
                        args.append(self.expression())
                self.expect_op(")")
                e = ("call", line, e, args)
            elif self.at_op("["):
                line = self.advance()[2]
                idx = self.expression()
                self.expect_op("]")
                e = ("index", line, e, idx)
            else:
                return e

    def primary(self):
        t = self.peek()
        kind, val, line = t
        if kind in ("int", "float", "str"):
            self.advance()
            return ("const", line, val)
        if kind == "id":
            self.advance()
            return ("var", line, val)
        if kind == "kw":
            if val in ("true", "false", "nil"):
                self.advance()
                return ("const", line, {"true": True, "false": False, "nil": None}[val])
            if val == "fn":
                self.advance()
                return self.function_rest("anonymous", line)
        if kind == "op":
            if val == "(":
                self.advance()
                e = self.expression()
                self.expect_op(")")
                return ("paren", line, e, "paren") if e[0] in ("var", "index") else e
            if val == "[":
                self.advance()
                items = []
                if not self.at_op("]"):
                    items.append(self.expression())
                    while self.at_op(","):
                        self.advance()
                        items.append(self.expression())
                self.expect_op("]")
                return ("list", line, items)
            if val == "{":
                self.advance()
                pairs = []
                if not self.at_op("}"):
                    while True:
                        k = self.expression()
                        self.expect_op(":")
                        pairs.append((k, self.expression()))
                        if self.at_op(","):
                            self.advance()
                            continue
                        break
                self.expect_op("}")
                return ("map", line, pairs)
        self.fail()


# ---------------------------------------------------------------- runtime
class Function:
    __slots__ = ("name", "params", "body", "env")

    def __init__(self, name, params, body, env):
        self.name, self.params, self.body, self.env = name, params, body, env


class Builtin:
    __slots__ = ("name", "fn", "arity")

    def __init__(self, name, fn, arity):
        self.name, self.fn, self.arity = name, fn, arity


class Env:
    __slots__ = ("vars", "parent")

    def __init__(self, parent=None):
        self.vars, self.parent = {}, parent

    def declare(self, name, value, line):
        if name in self.vars:
            raise TallyRuntimeError(line, f"variable '{name}' already declared")
        self.vars[name] = value

    def find(self, name, line):
        e = self
        while e is not None:
            if name in e.vars:
                return e
            e = e.parent
        raise TallyRuntimeError(line, f"undefined variable '{name}'")


class BreakSignal(Exception):
    pass


class ContinueSignal(Exception):
    pass


class ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value


def type_name(v):
    if v is None:
        return "nil"
    t = type(v)
    if t is bool:
        return "bool"
    if t is int:
        return "int"
    if t is float:
        return "float"
    if t is str:
        return "string"
    if t is list:
        return "list"
    if t is dict:
        return "map"
    return "function"


def is_num(v):
    t = type(v)
    return t is int or t is float


def truthy(v):
    return not (v is None or v is False)


def quote(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'


def show(v, top=True):
    t = type(v)
    if v is None:
        return "nil"
    if t is bool:
        return "true" if v else "false"
    if t is int:
        return str(v)
    if t is float:
        return repr(v)
    if t is str:
        return v if top else quote(v)
    if t is list:
        return "[" + ", ".join(show(x, False) for x in v) + "]"
    if t is dict:
        return "{" + ", ".join(show(k, False) + ": " + show(x, False) for k, x in v.items()) + "}"
    if t is Function:
        return f"<fn {v.name}>"
    return f"<builtin {v.name}>"


def equal(a, b):
    if is_num(a) and is_num(b):
        return a == b
    ta, tb = type(a), type(b)
    if ta is not tb:
        return False
    if ta is list:
        return len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b))
    if ta is dict:
        return a.keys() == b.keys() and all(equal(a[k], b[k]) for k in a)
    if ta in (Function, Builtin):
        return a is b
    return a == b


def check_key(k, line):
    t = type(k)
    if t is not str and t is not int:
        raise TallyRuntimeError(line, f"invalid map key type: {type_name(k)}")


def check_index(seq, i, line):
    if type(i) is not int:
        raise TallyRuntimeError(line, f"index must be an int, got {type_name(i)}")
    if not 0 <= i < len(seq):
        raise TallyRuntimeError(line, f"index {i} out of range for length {len(seq)}")


def arith(op, a, b, line):
    if is_num(a) and is_num(b):
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if b == 0:
            raise TallyRuntimeError(line, "division by zero")
        if op == "/":
            return a / b
        if op == "//":
            return a // b
        return a % b
    if op == "+":
        ta, tb = type(a), type(b)
        if ta is str and tb is str:
            return a + b
        if ta is list and tb is list:
            return a + b
    raise TallyRuntimeError(line, f"cannot apply '{op}' to {type_name(a)} and {type_name(b)}")


def compare(op, a, b, line):
    if op == "==":
        return equal(a, b)
    if op == "!=":
        return not equal(a, b)
    if (is_num(a) and is_num(b)) or (type(a) is str and type(b) is str):
        if op == "<":
            return a < b
        if op == "<=":
            return a <= b
        if op == ">":
            return a > b
        return a >= b
    raise TallyRuntimeError(line, f"cannot apply '{op}' to {type_name(a)} and {type_name(b)}")


class Interpreter:
    def __init__(self):
        self.builtins = Env()
        for name, fn, arity in [
            ("print", self.b_print, None), ("len", self.b_len, 1), ("str", lambda l, x: show(x), 1),
            ("int", self.b_int, 1), ("type", lambda l, x: type_name(x), 1), ("push", self.b_push, 2),
            ("pop", self.b_pop, 1), ("keys", self.b_keys, 1), ("has", self.b_has, 2),
            ("range", self.b_range, None), ("input", self.b_input, 0)]:
            self.builtins.vars[name] = Builtin(name, fn, arity)
        self.globals = Env(self.builtins)
        self.out = sys.stdout

    # builtins: fn(line, *args)
    def b_print(self, line, *args):
        self.out.write(" ".join(show(a) for a in args) + "\n")

    def b_len(self, line, x):
        if type(x) in (str, list, dict):
            return len(x)
        raise TallyRuntimeError(line, f"bad argument to len: {type_name(x)}")

    def b_int(self, line, x):
        t = type(x)
        if t is int:
            return x
        if t is float:
            return int(x)
        if t is str:
            s = x.strip(" \t\n\r\f\v")
            body = s[1:] if s.startswith("-") else s
            if body and all("0" <= c <= "9" for c in body):
                return int(s)
            raise TallyRuntimeError(line, f"invalid int literal: {quote(x)}")
        raise TallyRuntimeError(line, f"bad argument to int: {type_name(x)}")

    def b_push(self, line, lst, v):
        if type(lst) is not list:
            raise TallyRuntimeError(line, f"bad argument to push: {type_name(lst)}")
        lst.append(v)

    def b_pop(self, line, lst):
        if type(lst) is not list:
            raise TallyRuntimeError(line, f"bad argument to pop: {type_name(lst)}")
        if not lst:
            raise TallyRuntimeError(line, "pop from empty list")
        return lst.pop()

    def b_keys(self, line, m):
        if type(m) is not dict:
            raise TallyRuntimeError(line, f"bad argument to keys: {type_name(m)}")
        return list(m.keys())

    def b_has(self, line, m, k):
        if type(m) is not dict:
            raise TallyRuntimeError(line, f"bad argument to has: {type_name(m)}")
        check_key(k, line)
        return k in m

    def b_range(self, line, *args):
        if len(args) not in (1, 2):
            raise TallyRuntimeError(line, f"wrong number of arguments: range expects 1 or 2, got {len(args)}")
        for a in args:
            if type(a) is not int:
                raise TallyRuntimeError(line, f"bad argument to range: {type_name(a)}")
        return list(range(*args))

    def b_input(self, line):
        self.out.flush()
        s = sys.stdin.readline()
        if s == "":
            return None
        return s[:-1] if s.endswith("\n") else s

    # statements
    def exec_block(self, stmts, env):
        for s in stmts:
            self.exec(s, env)

    def exec(self, s, env):
        k = s[0]
        if k == "expr":
            self.eval(s[2], env)
        elif k == "let":
            env.declare(s[2], self.eval(s[3], env), s[1])
        elif k == "assign":
            target, line = s[2], s[1]
            if target[0] == "var":
                v = self.eval(s[3], env)
                env.find(target[2], target[1]).vars[target[2]] = v
            else:
                obj = self.eval(target[2], env)
                idx = self.eval(target[3], env)
                v = self.eval(s[3], env)
                t = type(obj)
                if t is list:
                    check_index(obj, idx, target[1])
                    obj[idx] = v
                elif t is dict:
                    check_key(idx, target[1])
                    obj[idx] = v
                else:
                    raise TallyRuntimeError(target[1], f"cannot assign to index of {type_name(obj)}")
        elif k == "if":
            for cond, body in s[2]:
                if truthy(self.eval(cond, env)):
                    self.exec_block(body, Env(env))
                    return
            if s[3] is not None:
                self.exec_block(s[3], Env(env))
        elif k == "while":
            while truthy(self.eval(s[2], env)):
                try:
                    self.exec_block(s[3], Env(env))
                except BreakSignal:
                    break
                except ContinueSignal:
                    continue
        elif k == "for":
            it = self.eval(s[3], env)
            t = type(it)
            if t is list:
                items = list(it)
            elif t is str:
                items = list(it)
            elif t is dict:
                items = list(it.keys())
            else:
                raise TallyRuntimeError(s[1], f"cannot iterate over {type_name(it)}")
            for x in items:
                e = Env(env)
                e.vars[s[2]] = x
                try:
                    self.exec_block(s[4], e)
                except BreakSignal:
                    break
                except ContinueSignal:
                    continue
        elif k == "block":
            self.exec_block(s[2], Env(env))
        elif k == "return":
            raise ReturnSignal(None if s[2] is None else self.eval(s[2], env))
        elif k == "break":
            raise BreakSignal()
        elif k == "continue":
            raise ContinueSignal()

    # expressions
    def eval(self, e, env):
        k = e[0]
        if k == "const":
            return e[2]
        if k == "var":
            name = e[2]
            while env is not None:
                vs = env.vars
                if name in vs:
                    return vs[name]
                env = env.parent
            raise TallyRuntimeError(e[1], f"undefined variable '{name}'")
        if k == "bin":
            op = e[2]
            a = self.eval(e[3], env)
            b = self.eval(e[4], env)
            if op in COMPARE:
                return compare(op, a, b, e[1])
            return arith(op, a, b, e[1])
        if k == "call":
            f = self.eval(e[2], env)
            args = [self.eval(a, env) for a in e[3]]
            return self.call(f, args, e[1])
        if k == "index":
            obj = self.eval(e[2], env)
            idx = self.eval(e[3], env)
            t = type(obj)
            if t is list or t is str:
                check_index(obj, idx, e[1])
                return obj[idx]
            if t is dict:
                check_key(idx, e[1])
                if idx not in obj:
                    raise TallyRuntimeError(e[1], f"key not found: {show(idx, False)}")
                return obj[idx]
            raise TallyRuntimeError(e[1], f"cannot index {type_name(obj)}")
        if k == "and":
            a = self.eval(e[2], env)
            return self.eval(e[3], env) if truthy(a) else a
        if k == "or":
            a = self.eval(e[2], env)
            return a if truthy(a) else self.eval(e[3], env)
        if k == "not":
            return not truthy(self.eval(e[2], env))
        if k == "neg":
            v = self.eval(e[2], env)
            if is_num(v):
                return -v
            raise TallyRuntimeError(e[1], f"cannot apply '-' to {type_name(v)}")
        if k == "paren":
            return self.eval(e[2], env)
        if k == "list":
            return [self.eval(x, env) for x in e[2]]
        if k == "map":
            m = {}
            for ke, ve in e[2]:
                key = self.eval(ke, env)
                check_key(key, ke[1])
                m[key] = self.eval(ve, env)
            return m
        if k == "fn":
            return Function(e[2], e[3], e[4], env)
        raise AssertionError(k)

    def call(self, f, args, line):
        t = type(f)
        if t is Function:
            if len(args) != len(f.params):
                raise TallyRuntimeError(line, f"wrong number of arguments: {f.name} expects {len(f.params)}, got {len(args)}")
            env = Env(f.env)
            env.vars.update(zip(f.params, args))
            try:
                self.exec_block(f.body, env)
            except ReturnSignal as r:
                return r.value
            return None
        if t is Builtin:
            if f.arity is not None and len(args) != f.arity:
                raise TallyRuntimeError(line, f"wrong number of arguments: {f.name} expects {f.arity}, got {len(args)}")
            return f.fn(line, *args)
        raise TallyRuntimeError(line, f"cannot call {type_name(f)}")


def main():
    if len(sys.argv) != 2:
        print("usage: python3 tally.py FILE", file=sys.stderr)
        return 2
    try:
        with open(sys.argv[1], encoding="utf-8") as fh:
            src = fh.read()
    except OSError:
        print("usage: python3 tally.py FILE", file=sys.stderr)
        return 2
    try:
        prog = Parser(lex(src)).program()
    except TallySyntaxError as e:
        print(f"Syntax error on line {e.line}: {e.msg}", file=sys.stderr)
        return 2
    interp = Interpreter()
    try:
        interp.exec_block(prog, interp.globals)
    except TallyRuntimeError as e:
        sys.stdout.flush()
        print(f"Error on line {e.line}: {e.msg}", file=sys.stderr)
        return 1
    finally:
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.setrecursionlimit(1_000_000)
    sys.set_int_max_str_digits(0)
    threading.stack_size(512 * 1024 * 1024)
    result = []
    th = threading.Thread(target=lambda: result.append(main()))
    th.start()
    th.join()
    sys.exit(result[0] if result else 1)
