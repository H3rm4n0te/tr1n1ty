fn add(a, b) { return a + b; }
let data = [
  {"name": "Ann", "tags": ["x", "y"], "score": 9.5},
  {"name": "Bob", "tags": [], "score": 7, "extra": {}},
  [nil, true, false, [[]]],
  add,
  fn (q) { return q; },
  len
];
print(data);
print(data[0]);
print(str(data[2]), len(str(data[2])));
print({1: {2: {3: [4, "five"]}}});
print([[1, 2], [3, 4]], [{}], [[]]);
print();
print("a", 1, nil, [1], {"k": "v"});
print({"q": "say \"hi\"\n"});
