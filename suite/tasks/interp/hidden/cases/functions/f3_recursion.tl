fn fact(n) {
  if n <= 1 { return 1; }
  return n * fact(n - 1);
}
print(fact(10), fact(25));
let memo = {};
fn fib(n) {
  if n < 2 { return n; }
  if has(memo, n) { return memo[n]; }
  let v = fib(n - 1) + fib(n - 2);
  memo[n] = v;
  return v;
}
print(fib(20), fib(90));
fn slow_fib(n) {
  if n < 2 { return n; }
  return slow_fib(n - 1) + slow_fib(n - 2);
}
print(slow_fib(15));
fn is_even(n) { if n == 0 { return true; } return is_odd(n - 1); }
fn is_odd(n) { if n == 0 { return false; } return is_even(n - 1); }
print(is_even(101), is_odd(101), is_even(0));
fn ack(m, n) {
  if m == 0 { return n + 1; }
  if n == 0 { return ack(m - 1, 1); }
  return ack(m - 1, ack(m, n - 1));
}
print(ack(2, 3));
fn hanoi(k, from, to, via, moves) {
  if k == 0 { return; }
  hanoi(k - 1, from, via, to, moves);
  push(moves, from + to);
  hanoi(k - 1, via, to, from, moves);
}
let mv = [];
hanoi(3, "A", "C", "B", mv);
print(len(mv), mv);
