fn make_adder(n) { return fn (x) { return x + n; }; }
fn compose(f, g) { return fn (x) { return f(g(x)); }; }
fn twice(f) { return compose(f, f); }
let add5 = make_adder(5);
let times3 = fn (x) { return x * 3; };
print(add5(1), compose(add5, times3)(2), compose(times3, add5)(2));
print(twice(add5)(0), twice(twice(times3))(1));
fn apply_n(f, n, x) {
  while n > 0 { x = f(x); n = n - 1; }
  return x;
}
print(apply_n(make_adder(2), 10, 0), apply_n(times3, 5, 1));
fn curry(f) { return fn (a) { return fn (b) { return f(a, b); }; }; }
let cadd = curry(fn (a, b) { return a + b; });
print(cadd(3)(4), cadd("x")("y"));
let adders = map3(make_adder);
fn map3(f) { return [f(1), f(2), f(3)]; }
