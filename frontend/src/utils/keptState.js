// Like useState, but the value is kept in memory when the component closes (e.g. switching tabs)
// and comes back when it opens again. A page refresh clears everything.
// Updates made while the component is closed (a search still running) are kept too.
import { useCallback, useSyncExternalStore } from 'react';

const store = {};
const listeners = new Set();
const subscribe = (listener) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

export default function useKept(key, initial) {
  if (!(key in store)) store[key] = initial;
  const value = useSyncExternalStore(subscribe, () => store[key]);
  const set = useCallback((next) => {
    store[key] = typeof next === 'function' ? next(store[key]) : next;
    listeners.forEach(l => l());
  }, [key]);
  return [value, set];
}
