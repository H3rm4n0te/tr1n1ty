fn noret() { let x = 1; }
fn bare() { return; }
fn early(n) {
  if n > 0 {
    if n > 10 { return "big"; }
    return "small";
  }
  print("non-positive");
}
print(noret(), bare());
print(early(50), early(3));
print(early(-1));
fn loud(v) { print("evaluating", v); return v; }
print(loud(1) + loud(2), loud(3));
fn first_neg(xs) {
  for x in xs { if x < 0 { return x; } }
  return "none";
}
print(first_neg([3, -4, -5]), first_neg([1]));
fn two() { return 1; return 2; }
print(two());
fn args_order(a, b, c) { return [a, b, c]; }
print(args_order(loud("a"), loud("b"), loud("c")));
