print("never");
for i in range(3) {
  fn stop() {
    print(i);
    break;
  }
  stop();
}
