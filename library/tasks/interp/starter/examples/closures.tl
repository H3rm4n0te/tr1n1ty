fn make_greeter(greeting) {
  let times = 0;
  return fn (who) {
    times = times + 1;
    return greeting + ", " + who + " #" + str(times);
  };
}
let hi = make_greeter("Hi");
let yo = make_greeter("Yo");
print(hi("Ann"));
print(hi("Bob"));
print(yo("Cy"));
fn fib(n) { if n < 2 { return n; } return fib(n - 1) + fib(n - 2); }
print(fib(12), hi);
let x = "outer";
{
  let x = "inner";
  print(x);
}
print(x);
