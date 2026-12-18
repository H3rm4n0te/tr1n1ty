for i in [1, 2, 3] {
  i = i * 100;
  print(i);
}
let m = {"x": 1, "y": 2, 3: "z"};
for k in m { print(k, type(k)); }
let i = 0;
while i < 3 {
  let fresh = i;
  i = i + 1;
}
print("ok", i);
let total = 0;
for row in [[1, 2], [3], []] {
  for cell in row { total = total + cell; }
}
print(total);
for ch in "" { print("never"); }
for e in [] { print("never"); }
for k in {} { print("never"); }
print("end");
