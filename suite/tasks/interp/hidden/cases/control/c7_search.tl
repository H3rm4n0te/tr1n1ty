let grid = [
  [1, 2, 3, 4],
  [5, 6, 7, 8],
  [9, 10, 11, 12]
];
let target = 7;
let pos = nil;
let r = 0;
while r < len(grid) {
  let found = false;
  for c in range(len(grid[r])) {
    if grid[r][c] == target {
      pos = [r, c];
      found = true;
      break;
    }
  }
  if found { break; }
  r = r + 1;
}
print(pos, r);
let steps = 0;
let x = 27;
while x != 1 {
  if x % 2 == 0 { x = x // 2; } else { x = 3 * x + 1; }
  steps = steps + 1;
}
print(steps);
let evens = 0;
let odds = 0;
for row in grid {
  for v in row {
    if v > 10 { break; }
    if v % 2 == 0 { evens = evens + 1; continue; }
    odds = odds + 1;
  }
}
print(evens, odds);
