fn make_counter() {
  let count = 0;
  fn increment() {
    count = count + 1;
    return count;
  }
  return increment;
}
let c1 = make_counter();
let c2 = make_counter();
print(c1(), c1(), c2(), c1(), c2());
let c3 = c1;
print(c3(), c1());
fn make_acc(start) {
  return fn (x) {
    start = start + x;
    return start;
  };
}
let acc = make_acc(100);
acc(10);
print(acc(5), make_acc(0)(1));
