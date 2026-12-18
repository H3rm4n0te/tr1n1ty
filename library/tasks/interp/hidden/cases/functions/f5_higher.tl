fn map(lst, f) { let out = []; for x in lst { push(out, f(x)); } return out; }
fn filter(lst, f) { let out = []; for x in lst { if f(x) { push(out, x); } } return out; }
fn reduce(lst, f, init) { let acc = init; for x in lst { acc = f(acc, x); } return acc; }
let nums = range(1, 11);
let squares = map(nums, fn (x) { return x * x; });
print(squares);
print(filter(squares, fn (x) { return x % 2 == 0; }));
print(reduce(nums, fn (a, b) { return a + b; }, 0));
print(reduce(map(["a", "b", "c"], str), fn (a, b) { return b + a; }, ""));
fn add(a, b) { return a + b; }
fn sub(a, b) { return a - b; }
let ops = {"+": add, "-": sub, "*": fn (a, b) { return a * b; }};
for op in ops { print(op, ops[op](7, 3), ops[op]); }
print(fn (x) { return x * 2; }(21));
print(map([len, str, type], fn (f) { return f([1]); }));
let table = [add, sub];
print(table[1](10, 4), table);
