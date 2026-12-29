import { sendForm, setDeck } from "./api.js";
import { forgetSlots, getUses, restoreImages, restoreUses, setDeckSides } from "./custom-images.js";
import { showFirstPage, updatePreview } from "./preview-page.js";
import { load, save } from "./storage.js";

const deckName = document.getElementById("deck-name");
const deckDetails = document.getElementById("deck-details");
const NO_DECK = { name: deckName.textContent, details: deckDetails.textContent };
const undoButton = document.getElementById("undo-button");
const saveButton = document.getElementById("save-button");
const MAX_UNDO = 100;
const START = Symbol("start");

// The xml of MPCFill, which is what changes are made to. That way a changed deck is still a normal deck.
let deck = null;
let name = "";
let latest = 0;
// Of each picture in the deck, by its id
const names = new Map();
// Results of a search that can be added to the deck, by their id
const pictures = new Map();
// What to go back to, see edit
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

function getId(element) {
  return element?.querySelector("id")?.textContent ?? null;
}

// Every card in the deck. Copies with different backs are different cards. The same as deck_sides in
// frontend/app.py, which knows the names.
function getCards() {
  const backs = new Map(getElements("backs").flatMap((back) => getSlots(back).map((slot) => [slot, getId(back)])));
  const cards = new Map();
  for (const element of getElements("fronts")) {
    for (const slot of getSlots(element)) {
      const front = getId(element);
      const back = backs.get(slot) ?? null;
      const key = `${front} ${back}`;
      if (!cards.has(key)) {
        cards.set(key, { front, back, slots: [] });
      }
      cards.get(key).slots.push(slot);
    }
  }
  return [...cards.values()];
}

// The card in a slot: slots of all its copies, and the ids of its front and back. Undefined if there is none.
export function getCard(slot) {
  return getCards().find(({ slots }) => slots.includes(slot));
}

export function getName(id) {
  return names.get(id) ?? "Unknown card";
}

// Slots of the copies that have a picture on their front, and nothing on their back
export function getOneSidedSlots(id) {
  return getCards()
    .filter(({ front, back }) => front === id && back === null)
    .flatMap(({ slots }) => slots);
}

// How many cards have a picture on either side
export function countUses(id) {
  const elements = [...getElements("fronts"), ...getElements("backs")].filter((element) => getId(element) === id);
  return new Set(elements.flatMap(getSlots)).size;
}

// What was searched for to find a picture that is in the deck
export function getQuery(id) {
  const element = [...getElements("fronts"), ...getElements("backs")].find((other) => getId(other) === id);
  return element?.querySelector("query")?.textContent ?? "";
}

// Of all pictures in the deck
export function getCardNames() {
  const queries = [...getElements("fronts"), ...getElements("backs")].map(
    (element) => element.querySelector("query")?.textContent ?? "",
  );
  return [...new Set(queries)];
}

// Ids of all pictures in the deck
export function getPictures() {
  return [...new Set([...getElements("fronts"), ...getElements("backs")].map(getId))];
}

export function countCards() {
  return getElements("fronts").flatMap(getSlots).length;
}

function getSides() {
  return getCards().flatMap(({ front, back, slots }) => {
    const sides = [{ side: "front", id: front, name: getName(front), slots, replaces: back && getName(back) }];
    if (back !== null) {
      sides.push({ side: "back", id: back, name: getName(back), slots, replaces: getName(front) });
    }
    return sides;
  });
}

function serialise() {
  return new XMLSerializer().serializeToString(deck);
}

// Send the deck as it is now from the next request on
function useDeck(text) {
  // A copy, since browsers refuse to send a file that has changed since it was chosen
  setDeck(new Blob([text], { type: "text/xml" }));
  deckName.textContent = name;
  // The preview shows them once it is updated
  deckDetails.textContent = "";
  document.getElementById("deck-drop").classList.add("chosen");
  undoButton.hidden = history.length === 0;
  saveButton.hidden = !isChanged || deck === null;
  if (deck !== null) {
    save("deck", { name, text, isChanged });
  }
}

// Go back to how it was before there was a deck
function removeDeck() {
  setDeck(null);
  deckName.textContent = NO_DECK.name;
  deckDetails.textContent = NO_DECK.details;
  document.getElementById("deck-summary").hidden = true;
  document.getElementById("deck-drop").classList.remove("chosen");
  undoButton.hidden = history.length === 0;
  saveButton.hidden = true;
  save("deck", undefined);
}

export function hasDeck() {
  return deck !== null;
}

// Start an empty deck, which has to be followed by an edit that adds a card. That is undone together with
// this. Cardback is the id of the picture for cards without a back.
export function startDeck(cardback) {
  remember(START);
  deck = parse(
    "<order><details><quantity>0</quantity></details><fronts></fronts><backs></backs><cardback></cardback></order>",
  );
  deck.querySelector("cardback").textContent = cardback;
  name = "My deck.xml";
}

// Remember how it is now, to be able to go back to it
function remember(key) {
  history.push({ key, name, isChanged, text: deck && serialise(), before: getUses(), after: null });
  history = history.slice(-MAX_UNDO);
}

// Use a deck that isn't one that was changed here
async function loadDeck(text) {
  const number = ++latest;
  useDeck(text);

  // Before the preview, as images can be paired with cards that aren't in this deck. If it can't be read
  // then the preview shows why.
  const { sides } = await sendForm("/deck-sides").catch(() => ({ sides: [] }));
  if (number !== latest) {
    return;
  }
  for (const side of sides) {
    names.set(side.id, side.name);
  }
  setDeckSides(sides, false);
}

export async function openDeck(file) {
  const text = await file.text();
  const hadDeck = deck !== null;
  if (hadDeck) {
    remember(null);
  }
  const entry = hadDeck ? history.at(-1) : null;
  deck = parse(text);
  name = file.name;
  isChanged = false;
  showFirstPage();
  if (entry) {
    entry.after = entry.before;
    entry.isOtherDeck = true;
  }
  await loadDeck(text);
  if (entry) {
    entry.after = getUses();
  }
  await updatePreview();
}

// Change the deck, and the images on it, with the functions below and those in custom-images.js. Changes
// with the same key are undone together.
export function edit(change, key = null) {
  const last = history.at(-1);
  if (last?.key === START) {
    last.key = key;
  } else if (key === null || last?.key !== key) {
    remember(key);
  }
  change();
  isChanged = true;

  const quantity = deck.querySelector("order > details > quantity");
  if (quantity) {
    quantity.textContent = countCards();
  }
  latest += 1;
  useDeck(serialise());
  setDeckSides(getSides(), true);
  history.at(-1).after = getUses();
  updatePreview();
}

function takeOut(side, slots) {
  for (const element of getElements(side)) {
    setSlots(
      element,
      getSlots(element).filter((slot) => !slots.includes(slot)),
    );
  }
}

export function removeCopies(slots) {
  takeOut("fronts", slots);
  takeOut("backs", slots);
}

function getFreeSlots(count) {
  const used = [...getElements("fronts"), ...getElements("backs")].flatMap(getSlots).map(Number);
  const first = used.reduce((highest, number) => Math.max(highest, number || 0), 0) + 1;
  return Array.from({ length: count }, (_, i) => String(first + i));
}

// Add copies of the card in a slot. Returns their slots.
export function addCopies(slot, count) {
  const added = getFreeSlots(count);
  for (const element of [findElement("fronts", slot), findElement("backs", slot)]) {
    if (element) {
      setSlots(element, [...getSlots(element), ...added]);
    }
  }
  return added;
}

// Add copies of a new card with pictures that are in the deck or are known. Returns their slots.
export function addCards(id, count, back = null) {
  const added = getFreeSlots(count);
  setPicture(added, "front", id);
  if (back !== null) {
    setPicture(added, "back", back);
  }
  return added;
}

// Lets the result of a search be used in the functions below
export function knowPicture(picture) {
  pictures.set(picture.id, picture);
  names.set(picture.id, picture.name);
}

function createElement(picture) {
  if (!picture) {
    return null;
  }
  const element = deck.createElement("card");
  const contents = { id: picture.id, slots: "", name: picture.file_name, query: picture.query };
  for (const [tag, text] of Object.entries(contents)) {
    const child = deck.createElement(tag);
    child.textContent = text;
    element.append(child);
  }
  return element;
}

// Use a picture that is in the deck, or is known, as the front or back of copies, or null for no back
export function setPicture(slots, side, id) {
  const sides = `${side}s`;
  // It could be removed from where it was
  const picture = [...getElements("fronts"), ...getElements("backs")].find((other) => getId(other) === id);
  const copy = picture?.cloneNode(true) ?? createElement(pictures.get(id));
  takeOut(sides, slots);
  if (id === null) {
    return;
  }

  let element = getElements(sides).find((other) => getId(other) === id);
  if (!element) {
    element = copy;
    element.querySelector("slots").textContent = "";
    let parent = deck.querySelector(`order > ${sides}`);
    if (!parent) {
      parent = deck.createElement(sides);
      deck.querySelector("order > fronts").after(parent);
    }
    parent.append(element);
  }
  setSlots(element, [...getSlots(element), ...slots]);
}

undoButton.addEventListener("click", () => {
  const { text, before, after, isOtherDeck, ...previous } = history.pop();
  // What is changed from here on is undone separately
  if (history.length > 0) {
    history.at(-1).key = null;
  }
  deck = text === null ? null : parse(text);
  ({ name, isChanged } = previous);
  latest += 1;
  if (deck === null) {
    removeDeck();
  } else {
    useDeck(text);
  }
  if (isOtherDeck) {
    forgetSlots();
  }
  restoreUses(before, after);
  setDeckSides(getSides(), true);
  updatePreview();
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
    await loadDeck(savedDeck.text);
    await updatePreview();
  }
  await restoreImages(savedImages);
}

restore();
