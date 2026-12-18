let people = [{"name": "Ada", "langs": ["math"]}, {"name": "Linus", "langs": []}];
push(people[1]["langs"], "C");
people[0]["year"] = 1815;
print(people);
let inventory = {"apples": 3, 7: "lucky"};
inventory["pears"] = 0;
inventory["apples"] = inventory["apples"] + 1;
for k in inventory { print(k, "->", inventory[k]); }
print(keys(inventory), has(inventory, 7), has(inventory, "7"));
print(["tab\there", "quote\"", nil, 2.0, [], {}]);
