/**
 * Tiny pub/sub state store (zero dependencies).
 */
const state = {
  user: null,
  unreadCount: 0,
  authReady: false,
};

const listeners = new Set();

export function getState() {
  return { ...state };
}

export function setState(patch) {
  Object.assign(state, patch);
  const snapshot = getState();
  listeners.forEach((fn) => {
    try {
      fn(snapshot);
    } catch (err) {
      console.error("Store listener error:", err);
    }
  });
}

export function subscribe(fn) {
  listeners.add(fn);
  fn(getState());
  return () => listeners.delete(fn);
}
