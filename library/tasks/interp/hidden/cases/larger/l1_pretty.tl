# A small JSON-style pretty printer written in Tally.
fn escape(s) {
  let out = "";
  for ch in s {
    if ch == "\"" { out = out + "\\\""; }
    elif ch == "\\" { out = out + "\\\\"; }
    elif ch == "\n" { out = out + "\\n"; }
    else { out = out + ch; }
  }
  return "\"" + out + "\"";
}

fn spaces(n) {
  let s = "";
  for i in range(n) { s = s + "  "; }
  return s;
}

fn render(v, depth) {
  let t = type(v);
  if t == "nil" { return "null"; }
  elif t == "string" { return escape(v); }
  elif t == "list" {
    if len(v) == 0 { return "[]"; }
    let parts = [];
    for item in v { push(parts, spaces(depth + 1) + render(item, depth + 1)); }
    return "[\n" + join(parts, ",\n") + "\n" + spaces(depth) + "]";
  }
  elif t == "map" {
    if len(v) == 0 { return "{}"; }
    let parts = [];
    for k in v {
      let key = k;
      if type(k) == "int" { key = str(k); }
      push(parts, spaces(depth + 1) + escape(key) + ": " + render(v[k], depth + 1));
    }
    return "{\n" + join(parts, ",\n") + "\n" + spaces(depth) + "}";
  }
  return str(v);
}

fn join(parts, sep) {
  let out = "";
  for i in range(len(parts)) {
    if i > 0 { out = out + sep; }
    out = out + parts[i];
  }
  return out;
}

let doc = {
  "name": "tally",
  "version": [1, 0, 2],
  "stable": false,
  "ratio": 2 / 8,
  "big": 2 * 1000000000000000000000,
  "notes": "say \"hi\"\nbye \\o/",
  "deps": {},
  "tags": [],
  "matrix": [[1, 2], [3, [4, {"deep": nil}]]],
  42: {"answer": true}
};
print(render(doc, 0));
print(render([], 0), render("x", 3), render(-7, 0));
