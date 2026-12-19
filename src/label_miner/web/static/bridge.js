// Calls to Python (class Api in web/app.py). Every call answers with data, or
// throws a Problem with a title and a message for the user.

export class Problem extends Error {
  constructor({ title, message, stale = false }) {
    super(message);
    this.title = title;
    this.stale = stale;
  }
}

const ready = new Promise((resolve) => {
  if (window.pywebview?.api?.hello) resolve();
  else window.addEventListener("pywebviewready", resolve, { once: true });
});

export const api = new Proxy({}, {
  get: (_, name) => async (...args) => {
    await ready;
    const answer = await window.pywebview.api[name](...args);
    if (answer?.error) throw new Problem(answer.error);
    return answer;
  },
});
