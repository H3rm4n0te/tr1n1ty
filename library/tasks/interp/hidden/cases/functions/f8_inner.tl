fn sum_digits_list(xs) {
  fn digits(n) {
    if n < 10 { return n; }
    return n % 10 + digits(n // 10);
  }
  let out = [];
  for x in xs { push(out, digits(x)); }
  return out;
}
print(sum_digits_list([0, 9, 1234, 99999]));
fn memoize(f) {
  let cache = {};
  let calls = [0];
  fn wrapped(n) {
    if not has(cache, n) {
      calls[0] = calls[0] + 1;
      cache[n] = f(n);
    }
    return cache[n];
  }
  return [wrapped, calls];
}
let pair = memoize(fn (n) { return n * n; });
let sq = pair[0];
print(sq(4), sq(4), sq(5), sq(4), pair[1][0]);
fn local_builtin_shadow() {
  let str = fn (x) { return "custom"; };
  return str(1);
}
print(local_builtin_shadow(), str(1));
fn gen_ids(prefix) {
  let next = 0;
  return fn () {
    next = next + 1;
    return prefix + str(next);
  };
}
let a = gen_ids("a");
let b = gen_ids("b");
print(a(), a(), b(), a());
