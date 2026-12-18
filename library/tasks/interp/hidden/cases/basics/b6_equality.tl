print(1 == 1.0, 2 != 2.0, true == 1, false == 0);
print("1" == 1, nil == false, nil == nil, "ab" == "ab");
print([1, [2, "x"]] == [1, [2, "x"]], [1, 2] == [1, 2, 3], [true] == [1]);
print([1, 2.0] == [1.0, 2], [] == [], {} == {});
print({"a": 1, "b": [2]} == {"b": [2], "a": 1}, {"a": 1} == {"a": 1.0}, {"a": 1} == {"a": true});
print({1: "x"} == {"1": "x"}, [nil] == [false]);
fn f() { return 1; }
let g = f;
print(f == g, f == fn() { return 1; }, len == len, print == len);
print(1 != true, [1] != [1]);
