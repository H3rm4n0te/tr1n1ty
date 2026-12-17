let total = 0;
let line = input();
while line != nil {
  if line == "" { line = input(); continue; }
  total = total + int(line);
  line = input();
}
print("sum", total);
