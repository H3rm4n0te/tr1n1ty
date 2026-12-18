let m = {"b": 1, "a": 2};
m["c"] = 3;
m["b"] = 10;
print(m, len(m));
m[5] = "five";
m["5"] = "string five";
print(m[5], m["5"], has(m, 5), has(m, "a"), has(m, "zzz"), has(m, 6));
print(keys(m));
for k in m { print(k, m[k]); }
let empty = {};
print(empty, len(empty), keys(empty));
let inner = {"list": [1, 2], "map": {"x": nil}};
inner["map"]["y"] = true;
push(inner["list"], 3);
print(inner);
let ks = keys(m);
push(ks, "extra");
print(len(m), len(ks));
let counts = {};
for w in ["a", "b", "a", "c", "b", "a"] {
  if has(counts, w) { counts[w] = counts[w] + 1; } else { counts[w] = 1; }
}
print(counts);
