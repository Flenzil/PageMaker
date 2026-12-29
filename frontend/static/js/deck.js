import { sendForm, setDeck } from "./api.js";
import { getPairs, removeImage, restoreImages, restorePairs, setDeckSides } from "./custom-images.js";
import { showFirstPage, updatePreview } from "./preview-page.js";
import { load, save } from "./storage.js";

const deckName = document.getElementById("deck-name");
const undoButton = document.getElementById("undo-button");
const saveButton = document.getElementById("save-button");
const MAX_UNDO = 100;

// The xml of MPCFill, which is what changes are made to. That way a changed deck is still a normal deck.
let deck = null;
let name = "";
let latest = 0;
// What to go back to, see remember
let history = [];
// Whether it is different from the file that was chosen
let isChanged = false;

function parse(text) {
  const parsed = new DOMParser().parseFromString(text, "text/xml");
  return parsed.querySelector("parsererror") ? null : parsed;
}

function getElements(side) {
  return deck ? [...deck.querySelectorAll(`order > ${side} > card`)] : [];
}

function getSlots(element) {
  return (element.querySelector("slots")?.textContent ?? "").split(",").filter((slot) => slot !== "");
}

function setSlots(element, slots) {
  if (slots.length > 0) {
    element.querySelector("slots").textContent = slots.join(",");
  } else {
    element.remove();
  }
}

function findElement(side, slot) {
  return getElements(side).find((element) => getSlots(element).includes(slot));
}

// All copies of the card in a slot that have the same back, or null if there is none
export function getCardSlots(slot) {
  const front = findElement("fronts", slot);
  if (!front) {
    return null;
  }
  const back = findElement("backs", slot);
  return getSlots(front).filter((other) => findElement("backs", other) === back);
}

// A deck can't be empty
export function isOnlyCard(slot) {
  const total = getElements("fronts").reduce((sum, element) => sum + getSlots(element).length, 0);
  return getCardSlots(slot)?.length === total;
}

// Use the deck as it is now
async function applyDeck(text) {
  const number = ++latest;
  // A copy, since browsers refuse to send a file that has changed since it was chosen
  setDeck(new Blob([text], { type: "text/xml" }));
  deckName.textContent = name;
  document.getElementById("deck-drop").classList.add("chosen");
  showButtons();
  if (deck !== null) {
    save("deck", { name, text, isChanged });
  }

  // Before the preview, as images can be paired with cards that aren't in the deck any more. If it can't
  // be read then the preview shows why.
  const { sides } = await sendForm("/deck-sides").catch(() => ({ sides: [] }));
  if (number === latest) {
    setDeckSides(sides);
    await updatePreview();
  }
}

function serialise() {
  return new XMLSerializer().serializeToString(deck);
}

// Remember how it is now, to be able to go back to it. Changes with the same key are undone together.
function remember(key) {
  if (deck === null || (key !== null && history.at(-1)?.key === key)) {
    return;
  }
  history.push({ key, name, isChanged, text: serialise(), pairs: getPairs(), addedImage: null });
  history = history.slice(-MAX_UNDO);
}

// Lets undo remove an image that is about to be paired with a card
export function rememberImage(image) {
  remember(null);
  history.at(-1).addedImage = image;
  showButtons();
}

function showButtons() {
  undoButton.hidden = history.length === 0;
  saveButton.hidden = !isChanged || deck === null;
}

export async function openDeck(file) {
  const text = await file.text();
  remember(null);
  deck = parse(text);
  name = file.name;
  isChanged = false;
  showFirstPage();
  await applyDeck(text);
}

// Change the number of copies of the card in a slot, or remove it with 0. The first copies stay in the
// same slot. An image that takes its place is removed again by undo.
export function setCardCopies(slot, copies, { key = null, image = null } = {}) {
  const slots = getCardSlots(slot);
  if (slots === null || slots.length === copies) {
    return;
  }
  remember(key);
  history.at(-1).addedImage = image;
  isChanged = true;

  if (copies < slots.length) {
    const removed = new Set(slots.slice(copies));
    for (const element of [...getElements("fronts"), ...getElements("backs")]) {
      setSlots(element, getSlots(element).filter((other) => !removed.has(other)));
    }
  } else {
    const all = [...getElements("fronts"), ...getElements("backs")].flatMap(getSlots).map(Number);
    const first = all.reduce((highest, number) => Math.max(highest, number || 0), 0) + 1;
    const added = Array.from({ length: copies - slots.length }, (_, i) => String(first + i));
    for (const element of [findElement("fronts", slot), findElement("backs", slot)]) {
      if (element) {
        setSlots(element, [...getSlots(element), ...added]);
      }
    }
  }

  const quantity = deck.querySelector("order > details > quantity");
  if (quantity) {
    quantity.textContent = getElements("fronts").flatMap(getSlots).length;
  }
  return applyDeck(serialise());
}

undoButton.addEventListener("click", async () => {
  const { text, pairs, addedImage, ...previous } = history.pop();
  deck = parse(text);
  ({ name, isChanged } = previous);
  if (addedImage) {
    removeImage(addedImage);
  }
  restorePairs(pairs);
  await applyDeck(text);
});

saveButton.addEventListener("click", () => {
  const url = URL.createObjectURL(new Blob([serialise()], { type: "text/xml" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

// Continue with what was there before the page was refreshed
async function restore() {
  const [savedDeck, savedImages] = await Promise.all([load("deck"), load("images")]);
  // Unless something has been chosen in the meantime
  if (savedDeck && latest === 0) {
    ({ name, isChanged } = savedDeck);
    deck = parse(savedDeck.text);
    await applyDeck(savedDeck.text);
  }
  await restoreImages(savedImages);
}

restore();
