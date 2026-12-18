"""The query language: tokenizer, parser and evaluator (see README, "Query language")."""
import re
from dataclasses import dataclass
from datetime import date

from .errors import QueryError

FIELDS = {"id": "int", "priority": "int", "title": "str", "status": "str", "assignee": "str",
          "created": "date", "due": "date", "tags": "tags"}
OPS = {"int": {"=", "!=", "<", "<=", ">", ">="}, "date": {"=", "!=", "<", "<=", ">", ">="},
       "str": {"=", "!=", "~"}, "tags": {"has"}}
WORD_CHARS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-.:")
ESCAPES = {'"': '"', "\\": "\\", "n": "\n", "t": "\t"}
_INT = re.compile(r"-?[0-9]+")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_LIMIT = re.compile(r"[0-9]+")


@dataclass
class Token:
    kind: str    # "word", "string", "op", "punct"
    text: str    # source text
    value: str   # unescaped value (strings) or text
    col: int


def tokenize(text):
    tokens, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in " \t\n\r":
            i += 1
        elif c in "()":
            tokens.append(Token("punct", c, c, i + 1)); i += 1
        elif text.startswith(("<=", ">=", "!="), i):
            tokens.append(Token("op", text[i:i + 2], text[i:i + 2], i + 1)); i += 2
        elif c in "=<>~":
            tokens.append(Token("op", c, c, i + 1)); i += 1
        elif c == '"':
            j, out = i + 1, []
            while True:
                if j >= n:
                    raise QueryError("unterminated string", i + 1)
                if text[j] == '"':
                    break
                if text[j] == "\\":
                    if j + 1 >= n:
                        raise QueryError("unterminated string", i + 1)
                    if text[j + 1] not in ESCAPES:
                        raise QueryError(f"invalid escape '\\{text[j + 1]}'", j + 1)
                    out.append(ESCAPES[text[j + 1]]); j += 2
                else:
                    out.append(text[j]); j += 1
            tokens.append(Token("string", text[i:j + 1], "".join(out), i + 1)); i = j + 1
        elif c in WORD_CHARS:
            j = i
            while j < n and text[j] in WORD_CHARS:
                j += 1
            tokens.append(Token("word", text[i:j], text[i:j], i + 1)); i = j
        else:
            raise QueryError(f"unexpected character '{c}'", i + 1)
    return tokens


def _is_modifier(tok):
    return tok is not None and tok.kind == "word" and tok.text.startswith(("sort:", "limit:"))


@dataclass
class Query:
    predicate: object      # callable(issue) -> bool, or None for "everything"
    sort_field: str = None
    sort_desc: bool = False
    limit: int = None

    def matches(self, issue):
        return self.predicate is None or self.predicate(issue)

    def apply(self, issues):
        out = [i for i in sorted(issues, key=lambda i: i.id) if self.matches(i)]
        if self.sort_field:
            f = self.sort_field
            present = [i for i in out if getattr(i, f) is not None]
            missing = [i for i in out if getattr(i, f) is None]
            present.sort(key=lambda i: getattr(i, f), reverse=self.sort_desc)
            out = present + missing
        if self.limit is not None:
            out = out[:self.limit]
        return out


class _Parser:
    def __init__(self, text):
        self.text = text
        self.toks = tokenize(text)
        self.pos = 0

    def peek(self):
        return self.toks[self.pos] if self.pos < len(self.toks) else None

    def next(self):
        tok = self.peek()
        if tok is None:
            raise QueryError("unexpected end of query", len(self.text) + 1)
        self.pos += 1
        return tok

    def unexpected(self, tok):
        raise QueryError(f"unexpected token '{tok.text}'", tok.col)

    def is_kw(self, tok, kw):
        return tok is not None and tok.kind == "word" and tok.text == kw

    def parse(self):
        pred = None
        if self.peek() is not None and not _is_modifier(self.peek()):
            pred = self.expr()
        q = Query(pred)
        seen = set()
        while self.peek() is not None:
            tok = self.next()
            if not _is_modifier(tok):
                self.unexpected(tok)
            name, arg = tok.text.split(":", 1)
            if name in seen:
                raise QueryError(f"duplicate modifier '{name}'", tok.col)
            seen.add(name)
            if name == "sort":
                desc = arg.startswith("-")
                field = arg[1:] if desc else arg
                if field not in FIELDS or field == "tags":
                    raise QueryError(f"invalid sort field '{field}'", tok.col)
                q.sort_field, q.sort_desc = field, desc
            else:
                if not _LIMIT.fullmatch(arg):
                    raise QueryError(f"invalid limit '{arg}'", tok.col)
                q.limit = int(arg)
        return q

    def expr(self):
        left = self.and_expr()
        while self.is_kw(self.peek(), "or"):
            self.next()
            right = self.and_expr()
            left = (lambda a, b: lambda i: a(i) or b(i))(left, right)
        return left

    def and_expr(self):
        left = self.not_expr()
        while self.is_kw(self.peek(), "and"):
            self.next()
            right = self.not_expr()
            left = (lambda a, b: lambda i: a(i) and b(i))(left, right)
        return left

    def not_expr(self):
        if self.is_kw(self.peek(), "not"):
            self.next()
            inner = self.not_expr()
            return lambda i: not inner(i)
        return self.primary()

    def primary(self):
        tok = self.next()
        if tok.kind == "punct" and tok.text == "(":
            inner = self.expr()
            close = self.next()
            if not (close.kind == "punct" and close.text == ")"):
                self.unexpected(close)
            return inner
        if tok.kind != "word" or tok.text in ("and", "or", "not", "has") or _is_modifier(tok):
            self.unexpected(tok)
        return self.comparison(tok)

    def comparison(self, ftok):
        field = ftok.text
        if field not in FIELDS:
            raise QueryError(f"unknown field '{field}'", ftok.col)
        ftype = FIELDS[field]
        op = self.next()
        if op.kind == "op" or self.is_kw(op, "has"):
            if op.text not in OPS[ftype]:
                raise QueryError(f"operator '{op.text}' not allowed for field '{field}'", op.col)
        else:
            self.unexpected(op)
        vtok = self.next()
        if vtok.kind not in ("word", "string"):
            self.unexpected(vtok)
        return self.make_test(field, ftype, op.text, vtok)

    def make_test(self, field, ftype, op, vtok):
        v = vtok.value
        if ftype == "tags":
            return lambda i: v in i.tags
        if ftype == "str":
            if op == "~":
                low = v.lower()
                return lambda i: low in getattr(i, field).lower()
            return (lambda i: getattr(i, field) == v) if op == "=" else (lambda i: getattr(i, field) != v)
        if ftype == "int":
            if not _INT.fullmatch(v):
                raise QueryError(f"invalid integer '{v}'", vtok.col)
            value = int(v)
        else:
            if field == "due" and v == "none" and op in ("=", "!="):
                return (lambda i: i.due is None) if op == "=" else (lambda i: i.due is not None)
            try:
                if not _DATE.fullmatch(v):
                    raise ValueError
                value = date.fromisoformat(v)
            except ValueError:
                raise QueryError(f"invalid date '{v}'", vtok.col) from None
        cmp = _CMP[op]
        return lambda i: getattr(i, field) is not None and cmp(getattr(i, field), value)


_CMP = {"=": lambda a, b: a == b, "!=": lambda a, b: a != b, "<": lambda a, b: a < b,
        "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b}


def parse(text):
    """Parse a query string into a Query. Raises QueryError."""
    return _Parser(text).parse()
