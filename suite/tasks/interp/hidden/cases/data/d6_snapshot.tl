let xs = [1, 2, 3];
for x in xs {
  push(xs, x * 10);
}
print(xs);
let m = {"a": 1, "b": 2};
let seen = [];
for k in m {
  m[k + k] = 0;
  push(seen, k);
}
print(seen, keys(m));
let ys = [5, 6, 7];
for y in ys {
  ys[2] = 700;
  print(y);
}
print(ys);
