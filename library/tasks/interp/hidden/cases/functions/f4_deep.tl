fn sum_to(n) {
  if n == 0 { return 0; }
  return n + sum_to(n - 1);
}
print(sum_to(5000));
fn build(n) {
  if n == 0 { return nil; }
  return {"value": n, "next": build(n - 1)};
}
fn length(node) {
  if node == nil { return 0; }
  return 1 + length(node["next"]);
}
let chain = build(4000);
print(length(chain), chain["value"], chain["next"]["value"]);
fn countdown(n, acc) {
  if n == 0 { return acc; }
  push(acc, n);
  return countdown(n - 1, acc);
}
print(len(countdown(5000, [])));
