// Talks to the server. The deck is kept here, as it can be dropped onto the page instead of
// being chosen with the file input.
let deck = null;
let customImages = [];

export function setDeck(file) {
  deck = file;
}

// See CustomImage in src/card.py
export function setCustomImages(images) {
  customImages = images;
}

export function hasDeck() {
  return deck !== null;
}

export async function request(url, options = {}) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error("Unable to reach the page maker. Is it still running?");
  }

  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body.error ?? "Something went wrong.");
  }
  return body;
}

// Send the chosen options and deck
export function sendForm(url) {
  const data = new FormData(document.getElementById("input-form"));
  if (deck) {
    data.append("deck", deck, "deck.xml");
    data.append("custom-images", JSON.stringify(customImages));
  }
  return request(url, { method: "POST", body: data });
}

export function showError(message) {
  const error = document.getElementById("error");
  error.textContent = message ?? "";
  error.hidden = !message;
}
