let v = "global";
fn show() { return v; }
fn shadow() {
  let v = "local";
  return [v, show()];
}
print(shadow(), v);
fn modify() { v = "modified"; }
modify();
print(v, show());
let len = fn (x) { return "my len"; };
print(len([1, 2, 3]));
fn uses_print() {
  let print = 5;
  return print + 1;
}
print(uses_print());
let n = 1;
fn outer() {
  let n = 2;
  fn inner() {
    n = n + 10;
    return n;
  }
  return [inner(), inner(), n];
}
print(outer(), n);
for v in ["a", "b"] { print(v); }
print(v);
