fn join(lst, sep) {
  let out = "";
  let first = true;
  for x in lst {
    if not first { out = out + sep; }
    out = out + str(x);
    first = false;
  }
  return out;
}
print(join([1, 2.5, "three", nil, [4]], ", "));
print(join([], "-"), "|", join(["solo"], "-"));
fn repeat(s, n) {
  let r = "";
  for i in range(n) { r = r + s; }
  return r;
}
print(repeat("ab", 3), len(repeat("xyz", 100)));
let digits = "";
for d in str(2 * 12345) { digits = digits + "<" + d + ">"; }
print(digits);
print(int("12") + 1, str(12) + str(1));
let s = "racecar";
let ok = true;
for i in range(len(s) // 2) {
  if s[i] != s[len(s) - 1 - i] { ok = false; }
}
print(s, ok);
