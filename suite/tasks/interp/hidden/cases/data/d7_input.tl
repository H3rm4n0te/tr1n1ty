# read words from stdin until end of input, count them, print sorted by word
let counts = {};
let order = [];
let line = input();
let lines = 0;
while line != nil {
  lines = lines + 1;
  let word = "";
  for ch in line + " " {
    if ch == " " {
      if word != "" {
        if not has(counts, word) { counts[word] = 0; push(order, word); }
        counts[word] = counts[word] + 1;
      }
      word = "";
    } else {
      word = word + ch;
    }
  }
  line = input();
}
# insertion sort
let i = 1;
while i < len(order) {
  let j = i;
  while j > 0 and order[j - 1] > order[j] {
    let tmp = order[j];
    order[j] = order[j - 1];
    order[j - 1] = tmp;
    j = j - 1;
  }
  i = i + 1;
}
for w in order { print(w + ": " + str(counts[w])); }
print("lines", lines, "unique", len(order));
print(input(), input());
