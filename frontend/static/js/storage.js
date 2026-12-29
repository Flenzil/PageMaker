// Keeps the deck and images in the browser, to still be there after the page is refreshed. They are only
// known to this browser, and everything still works if it doesn't allow this.
const STORE = "state";
const DELAY = 300; // ms, as changes often come right after each other

const timers = {};

function open() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open("page-maker", 1);
    request.onupgradeneeded = () => request.result.createObjectStore(STORE);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function use(mode, action) {
  const database = await open();
  try {
    return await new Promise((resolve, reject) => {
      const transaction = database.transaction(STORE, mode);
      const request = action(transaction.objectStore(STORE));
      transaction.oncomplete = () => resolve(request.result);
      transaction.onabort = () => reject(transaction.error);
    });
  } finally {
    database.close();
  }
}

export function save(key, value) {
  clearTimeout(timers[key]);
  timers[key] = setTimeout(() => {
    use("readwrite", (store) => store.put(value, key)).catch((error) => console.warn("Unable to save", key, error));
  }, DELAY);
}

// What was saved, or undefined
export function load(key) {
  return use("readonly", (store) => store.get(key)).catch(() => undefined);
}
