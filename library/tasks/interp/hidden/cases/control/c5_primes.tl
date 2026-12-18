let primes = [];
for n in range(2, 50) {
  let is_prime = true;
  for d in range(2, n) {
    if d * d > n { break; }
    if n % d == 0 { is_prime = false; break; }
  }
  if not is_prime { continue; }
  push(primes, n);
}
print(primes);
print(range(0), range(5, 5), range(7, 3), range(-2, 2));
let s = 0;
for i in range(1, 101) { s = s + i; }
print(s);
let found = nil;
for a in range(1, 30) {
  for b in range(a, 30) {
    let c2 = a * a + b * b;
    for c in range(b, 40) {
      if c * c == c2 and a + b + c == 24 { found = [a, b, c]; }
    }
  }
}
print(found);
