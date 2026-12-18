fn add_item(lst, v) { push(lst, v); }
fn set_key(m, k, v) { m[k] = v; }
let items = [1];
add_item(items, 2);
add_item(items, items[0] + items[1]);
print(items);
let cfg = {};
set_key(cfg, "debug", true);
set_key(cfg, "level", 3);
print(cfg);
let copy = items + [];
push(copy, "only in copy");
print(items, copy);
let rows = [];
let row = [0, 0];
push(rows, row);
push(rows, row);
rows[0][0] = 5;
print(rows);
fn reassign(lst) { lst = [42]; return lst; }
let orig = [1, 2, 3];
print(reassign(orig), orig);
let holder = {"list": items};
push(holder["list"], 99);
print(items);
