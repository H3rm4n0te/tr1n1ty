let i = 0;
let total = 0;
while true {
  i = i + 1;
  if i > 10 { break; }
  if i % 2 == 0 { continue; }
  total = total + i;
}
print(i, total);
let pairs = [];
for a in range(4) {
  for b in range(4) {
    if b == a { continue; }
    if b > a { break; }
    push(pairs, [a, b]);
  }
}
print(pairs);
let n = 0;
let out = [];
while n < 3 {
  n = n + 1;
  let k = 0;
  while true {
    k = k + 1;
    if k == 2 { continue; }
    if k > 4 { break; }
    push(out, n * 10 + k);
  }
}
print(out);
for c in "abcdef" {
  if c == "c" { continue; }
  if c == "e" { break; }
  print(c);
}
