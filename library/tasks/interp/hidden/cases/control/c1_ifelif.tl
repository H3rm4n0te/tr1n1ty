for i in range(1, 16) {
  if i % 15 == 0 { print("FizzBuzz"); }
  elif i % 3 == 0 { print("Fizz"); }
  elif i % 5 == 0 { print("Buzz"); }
  else { print(i); }
}
fn grade(n) {
  if n >= 90 { return "A"; } elif n >= 80 { return "B"; } elif n >= 70 { return "C"; }
  return "F";
}
print(grade(95), grade(85), grade(75), grade(10));
let x = 0;
if x { print("zero is truthy"); } else { print("never"); }
if nil { print("never"); } elif false { print("never"); }
print("done");
