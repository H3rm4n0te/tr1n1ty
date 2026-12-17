if 0 { print("0 is truthy"); }
if "" { print("empty string is truthy"); }
if [] { print("empty list is truthy"); } else { print("wrong"); }
if nil { print("wrong"); } else { print("nil is falsy"); }
print(nil or "default", 0 or 5, false or nil);
print(0 and 5, nil and 5, false and 1, 1 and 2 and 3);
print(false and undefined_name, true or undefined_name);
print(not nil, not 0, not false, not "");
print(true and false or true, false or true and false);
let calls = [];
fn t(v) { push(calls, v); return v; }
let r = t(1) and t(nil) and t(3);
print(r, calls);
r = t(false) or t(0) or t(9);
print(r, calls);
