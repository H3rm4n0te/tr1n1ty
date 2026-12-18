# N-queens: count all solutions for n = 1..7 and draw the first solution for n = 6.
fn solve(n) {
  let cols = [];
  for i in range(n) { push(cols, -1); }
  let used_col = {};
  let used_d1 = {};
  let used_d2 = {};
  let state = {"count": 0, "first": nil};

  fn place(row) {
    if row == n {
      state["count"] = state["count"] + 1;
      if state["first"] == nil { state["first"] = cols + []; }
      return;
    }
    for c in range(n) {
      if has(used_col, c) or has(used_d1, row + c) or has(used_d2, row - c) { continue; }
      cols[row] = c;
      used_col[c] = true;
      used_d1[row + c] = true;
      used_d2[row - c] = true;
      place(row + 1);
      used_col = without(used_col, c);
      used_d1 = without(used_d1, row + c);
      used_d2 = without(used_d2, row - c);
    }
  }
  place(0);
  return state;
}

fn without(m, key) {
  let out = {};
  for k in m { if k != key { out[k] = m[k]; } }
  return out;
}

let counts = [];
for n in range(1, 8) { push(counts, solve(n)["count"]); }
print(counts);
let s = solve(6);
print(s["first"]);
for c in s["first"] {
  let line = "";
  for i in range(6) {
    if i == c { line = line + "Q"; } else { line = line + "."; }
  }
  print(line);
}
