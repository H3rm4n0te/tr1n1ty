let fs = [];
for i in range(4) {
  push(fs, fn () { return i * i; });
}
let out = [];
for f in fs { push(out, f()); }
print(out);
let gs = [];
let n = 0;
while n < 3 {
  let captured = n;
  push(gs, fn () { return captured; });
  n = n + 1;
}
print(gs[0](), gs[1](), gs[2]());
let hs = [];
let shared = 0;
while shared < 3 {
  push(hs, fn () { return shared; });
  shared = shared + 1;
}
print(hs[0](), hs[2]());
fn make_pair() {
  let value = 0;
  let getter = fn () { return value; };
  let setter = fn (v) { value = v; };
  return {"get": getter, "set": setter};
}
let p = make_pair();
let q = make_pair();
p["set"](42);
print(p["get"](), q["get"]());
