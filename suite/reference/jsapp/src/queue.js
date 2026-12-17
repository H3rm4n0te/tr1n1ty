// Runs async tasks one at a time in call order. A failing task does not block later ones.
export class WriteQueue {
  #tail = Promise.resolve();

  run(task) {
    const result = this.#tail.then(() => task());
    this.#tail = result.catch(() => {});
    return result;
  }

  idle() {
    return this.#tail;
  }
}
