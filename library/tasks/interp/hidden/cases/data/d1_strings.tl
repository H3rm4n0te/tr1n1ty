let s = "Tab:\there \"quoted\" back\\slash";
print(s);
print([s, "line1\nline2"]);
print({"k\"ey": "v\\al"});
let t = "hello" + ", " + "world";
print(t, len(t), t[0], t[len(t) - 1]);
let rev = "";
for ch in "stressed" { rev = ch + rev; }
print(rev);
print("# not a comment", "a#b");   # but this is
print("multi\nline");
print(str("x\ty"), [str("x\ty")]);
print("" + "", len("\n\t\\\""));
