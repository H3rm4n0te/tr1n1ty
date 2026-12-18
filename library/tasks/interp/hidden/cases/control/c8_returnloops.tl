fn find(grid, t) {
  for r in range(len(grid)) {
    let c = 0;
    while c < len(grid[r]) {
      if grid[r][c] == t { return [r, c]; }
      c = c + 1;
    }
  }
  return nil;
}
print(find([[1, 2], [3, 4]], 4), find([[1]], 9));
let results = [];
for i in range(4) {
  fn first_multiple(k) {
    for j in range(1, 100) {
      if j % k == 0 and j > 5 { return j; }
    }
  }
  if i == 0 { continue; }
  push(results, first_multiple(i));
}
print(results);
fn count_until(limit) {
  let n = 0;
  while true {
    n = n + 1;
    if n == limit { break; }
  }
  return n;
}
print(count_until(7));
fn nothing() {
  for i in range(3) { if i == 1 { return; } }
  print("unreachable");
}
print(nothing());
