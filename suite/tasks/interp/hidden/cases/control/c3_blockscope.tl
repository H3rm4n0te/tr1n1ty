let x = 1;
{
  let x = 2;
  print("inner", x);
  {
    let x = x * 10;
    print("innermost", x);
  }
  print("inner again", x);
}
print("outer", x);
if true {
  let x = "if-block";
  print(x);
}
print(x);
let y = 5;
{
  y = y + 1;
  let z = 100;
}
print(y);
let count = 0;
while count < 3 {
  let tmp = count * 2;
  count = count + 1;
}
print(count);
for i in range(2) {
  let x = i + 50;
  print(x);
}
print(x);
