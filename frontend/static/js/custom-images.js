import { adjustTrim } from "./adjust.js";
import { request, setCustomImages, showError } from "./api.js";
import { save } from "./storage.js";

const list = document.getElementById("custom-image-list");
const template = document.getElementById("custom-image-template");
const dropTitle = document.getElementById("image-drop-title");
const dropDetails = document.getElementById("image-drop-details");
const MAX_COPIES = Number(template.content.querySelector(".custom-image-copies input").max);

// file:       the image itself
// name:       what the server calls it
// label:      its original file name
// url:        to show it with
// pairedWith: key of the side that is on its other side, see getSides, or null if it is a new card
// copies:     as a new card, including those with another image on the back
// pairCopies: how many copies of the card that it is paired with, or null for all of them
// slots:      those of the copies in the deck that it is on, or null if it isn't on a card of the deck
// trim:       how much to cut off around the card, in mm
// bitmap:     smaller version to draw the preview with
// row:        shows it in the list
let images = [];
let deckSides = [];
let adding = 0;
// Nothing is saved until what was saved before is back
let isRestoring = true;

// The custom image that belongs to the id of a card in the preview, if any
export function findCustomImage(id) {
  return images.find(({ name }) => id === `custom:${name}`);
}

// Everything that image could be paired with, of which it replaces the other side.
// key:      stays the same if the deck is changed
// card:     what both sides of a card have in common, as each copy can only be used for one of them
// replaces: name of the other side, or null if there is none
function getSides(image) {
  const customSides = images
    .filter((other) => other !== image && other.pairedWith === null)
    .map(({ name, label, copies }) => ({
      key: name,
      card: name,
      side: "front",
      id: name,
      name: label,
      copies,
      slots: null,
      replaces: null,
    }));
  return [...deckSides, ...customSides];
}

function getPairedSide(image) {
  return getSides(image).find(({ key }) => key === image.pairedWith);
}

// Other images that use copies of the same card
function getSharing(image, { card }) {
  return images.filter((other) => other !== image && getPairedSide(other)?.card === card);
}

function countCopies(sharing, { copies }) {
  return sharing.reduce((sum, { pairCopies }) => sum + (pairCopies ?? copies), 0);
}

// How many copies aren't paired with other images
function copiesLeft(image, side) {
  return side.copies - countCopies(getSharing(image, side), side);
}

function possibleSides(image) {
  return getSides(image).filter((side) => copiesLeft(image, side) > 0);
}

// How many cards image is on, and the most that it could be on
function getCopies(image) {
  if (image.pairedWith === null) {
    return { copies: image.copies, max: MAX_COPIES };
  }
  const side = getPairedSide(image);
  const copies = image.pairCopies ?? copiesLeft(image, side);
  // The same card can also be there without this image
  return { copies, max: MAX_COPIES - (side.copies - copies) };
}

// Change the number of cards that image is on. That is of both sides, also if it is paired.
function setCopies(image, copies) {
  if (image.pairedWith === null) {
    image.copies = copies;
    update();
    return;
  }

  const front = findFront(image);
  if (!front) {
    // Changes the deck, which is done in card-editor.js
    document.dispatchEvent(new CustomEvent("paired-copies-changed", { detail: { image, copies } }));
    return;
  }

  front.copies += copies - getCopies(image).copies;
  if (image.pairCopies !== null) {
    image.pairCopies = copies;
  }
  update();
}

function pairWith(image, key) {
  image.pairedWith = key;
  image.pairCopies = null;
  image.slots = null;
  // All copies that are left. It gets more if the card does, unless other images have some of them.
  if (key !== null && getSharing(image, getPairedSide(image)).length > 0) {
    image.pairCopies = copiesLeft(image, getPairedSide(image));
  }
}

// Returns whether anything had to change
function removeInvalidChoices() {
  let changed = false;
  // Such as when a different deck is chosen, or the other card is removed, paired itself or has less copies
  for (const image of images.filter(({ pairedWith }) => pairedWith !== null)) {
    const side = getPairedSide(image);
    let left = 0;
    if (side) {
      // Those before it have already been checked, and go first
      const isBefore = (other) => images.indexOf(other) < images.indexOf(image);
      left = side.copies - countCopies(getSharing(image, side).filter(isBefore), side);
    }

    if (left <= 0) {
      pairWith(image, null);
      changed = true;
    } else if (image.pairCopies > left) {
      image.pairCopies = left;
      changed = true;
    }
  }
  return changed;
}

function showTrim(edges, trim) {
  edges.querySelector(".adjusted")?.remove();

  if (![...edges.options].some(({ value }) => value === String(trim))) {
    const option = new Option(`Cut off ${trim} mm`, trim);
    option.className = "adjusted";
    edges.add(option, edges.querySelector("[value=adjust]"));
  }
  edges.value = trim;
}

async function chooseTrim(edges, image) {
  let trim = Number(edges.value);

  if (edges.value === "adjust") {
    try {
      trim = (await adjustTrim(image.url, image.trim)) ?? image.trim;
    } catch {
      showError(`Unable to show ${image.label}.`);
      trim = image.trim;
    }
  }

  const changed = trim !== image.trim;
  image.trim = trim;
  showTrim(edges, trim);
  if (changed) {
    notify();
  }
}

// Slots in which image is in front of a picture of the deck
function getCovered(image) {
  return image.slots && getKeptSide(image) === "back" ? image.slots : [];
}

// What shows up instead is decided in card-editor.js
function notifyUncovered(slots) {
  if (slots.length > 0) {
    document.dispatchEvent(new CustomEvent("fronts-uncovered", { detail: { slots } }));
  }
}

function createRow(image) {
  const row = template.content.cloneNode(true).firstElementChild;
  row.querySelector("img").src = image.url;

  const name = row.querySelector(".custom-image-name");
  name.textContent = image.label;
  name.dataset.tooltip = image.label;

  const copies = row.querySelector(".custom-image-copies input");
  for (const button of row.querySelectorAll(".stepper button")) {
    button.addEventListener("click", () => {
      setCopies(image, getCopies(image).copies + Number(button.dataset.step));
    });
  }
  copies.addEventListener("input", () => {
    // Keep the last number that was valid while typing
    if (copies.value !== "" && copies.checkValidity()) {
      setCopies(image, copies.valueAsNumber);
    }
  });
  copies.addEventListener("change", () => {
    copies.value = getCopies(image).copies;
  });

  const edges = row.querySelector(".custom-image-edges select");
  edges.setAttribute("aria-label", `Edges of ${image.label}`);
  showTrim(edges, image.trim);
  edges.addEventListener("change", () => chooseTrim(edges, image));

  const use = row.querySelector(".custom-image-use");
  use.setAttribute("aria-label", `Use ${image.label} as`);
  for (const radio of use.querySelectorAll("input")) {
    radio.name = `use-${image.name}`;
    radio.addEventListener("change", () => {
      const sides = possibleSides(image);
      const suggestion = sides.find(({ replaces }) => replaces === null) ?? sides[0];
      // As many as there were of the card that it was on
      const { copies: count } = getCopies(image);
      const uncovered = getCovered(image);
      pairWith(image, radio.value === "pair" ? suggestion.key : null);
      if (image.pairedWith === null) {
        image.copies = count;
      }
      update();
      notifyUncovered(uncovered);
    });
  }

  const card = row.querySelector(".custom-image-card");
  card.setAttribute("aria-label", `Card to pair ${image.label} with`);
  card.addEventListener("change", () => {
    const uncovered = getCovered(image);
    pairWith(image, card.value);
    update();
    notifyUncovered(uncovered);
  });

  const removeButton = row.querySelector(".custom-image-remove");
  removeButton.setAttribute("aria-label", `Remove ${image.label}`);
  removeButton.addEventListener("click", () => {
    const uncovered = getCovered(image);
    removeImage(image);
    URL.revokeObjectURL(image.url);
    update();
    notifyUncovered(uncovered);
  });

  return row;
}

function describeSide({ side, id, name, copies, replaces }) {
  let description = copies > 1 ? `${name} ×${copies}` : name;
  if (replaces !== null) {
    description += ` (replaces its ${side === "front" ? "back" : "front"}`;
    // Such as a token that has different tokens on its back
    const isAmbiguous = deckSides.filter((other) => other.side === side && other.id === id).length > 1;
    description += isAmbiguous ? `, ${replaces})` : ")";
  }
  return description;
}

// Show everything that can be changed by other images as well
function updateRow(image) {
  const { row } = image;
  const isPaired = image.pairedWith !== null;
  const sides = possibleSides(image);

  const pairButton = row.querySelector("[value=pair]");
  pairButton.checked = isPaired;
  pairButton.disabled = sides.length === 0;
  row.querySelector("[value=new]").checked = !isPaired;

  const card = row.querySelector(".custom-image-card");
  card.replaceChildren(...sides.map((side) => new Option(describeSide(side), side.key)));
  card.value = image.pairedWith ?? "";
  card.hidden = !isPaired;
  // There isn't always enough space for all of it
  card.dataset.tooltip = card.selectedOptions[0]?.text ?? "";

  row.querySelector(".custom-image-remove").dataset.tooltip = isPaired
    ? "Take this image off. The other side of the card stays."
    : "Remove this image.";

  const { copies, max } = getCopies(image);
  const number = row.querySelector(".custom-image-copies input");
  number.max = max;
  if (number.valueAsNumber !== copies) {
    number.value = copies;
  }
  row.querySelector(".stepper .down").disabled = copies <= 1;
  row.querySelector(".stepper .up").disabled = copies >= max;
}

function draw() {
  const rows = images.map(({ row }) => row);
  // Only if needed, as it takes the focus away
  if (rows.length !== list.children.length || rows.some((row, i) => row !== list.children[i])) {
    list.replaceChildren(...rows);
  }
  images.forEach(updateRow);
  list.hidden = images.length === 0;
  document.getElementById("controls").classList.toggle("has-images", images.length > 0);

  if (adding > 0) {
    dropTitle.textContent = `Adding ${adding} image${adding === 1 ? "" : "s"}...`;
  } else {
    dropTitle.textContent = images.length > 0 ? "Add more images" : "Drop your own images here";
  }
  dropDetails.hidden = images.length > 0 || adding > 0;
}

// Decide which copies in the deck each image is on. They stay the same as much as possible, as they are
// what the user sees and clicks on.
function assignSlots() {
  const users = new Map(images.map((image) => [image, getPairedSide(image)]));
  for (const [image, side] of users) {
    if (!side?.slots) {
      image.slots = null;
    }
  }

  for (const { card, slots } of deckSides.filter(({ side }) => side === "front")) {
    const free = new Set(slots);
    const sharing = images.filter((image) => users.get(image)?.card === card);
    const take = (image, candidates) => {
      const wanted = (image.pairCopies ?? slots.length) - image.slots.length;
      const taken = candidates.filter((slot) => free.has(slot)).slice(0, wanted);
      taken.forEach((slot) => free.delete(slot));
      image.slots.push(...taken);
    };

    for (const image of sharing) {
      const previous = image.slots ?? [];
      image.slots = [];
      take(image, previous);
    }
    for (const image of sharing) {
      take(image, [...free]);
    }
  }
}

// Send the images as they are now from the next request on
function saveImages() {
  assignSlots();
  setCustomImages(
    images.map((image) => {
      const { name, copies, pairCopies, slots, trim } = image;
      const paired = getPairedSide(image);
      if (!paired) {
        return { file_name: name, copies, trim };
      }
      const { side, id } = paired;
      return {
        file_name: name,
        [side === "front" ? "back_of" : "front_of"]: id,
        slots,
        copies: slots?.length ?? pairCopies,
        trim,
      };
    }),
  );

  if (!isRestoring) {
    save(
      "images",
      images.map(({ file, name, trim, copies, pairedWith, pairCopies, slots }) => ({
        file,
        name,
        trim,
        copies,
        pairedWith,
        pairCopies,
        slots,
      })),
    );
  }
}

function notify() {
  saveImages();
  document.dispatchEvent(new Event("custom-images-changed"));
}

function update() {
  removeInvalidChoices();
  draw();
  notify();
}

// The side of the deck that an image is behind: front or back
export function getKeptSide({ pairedWith }) {
  return JSON.parse(pairedWith)[0];
}

// Doesn't update the preview. If it is still the same deck, then images stay on the same slots.
export function setDeckSides(sides, isSameDeck) {
  deckSides = sides.map((side) => ({
    ...side,
    key: JSON.stringify([side.side, side.id, side.replaces]),
    card: JSON.stringify(side.slots),
    copies: side.slots.length,
  }));

  for (const image of images.filter(({ slots }) => slots !== null)) {
    if (isSameDeck) {
      const kept = getKeptSide(image);
      const side = deckSides.find((other) => other.side === kept && other.slots.includes(image.slots[0]));
      image.pairedWith = side?.key ?? null;
    } else {
      image.slots = null;
    }
  }

  removeInvalidChoices();
  draw();
  saveImages();
}

// For a different deck, where slots are other cards
export function forgetSlots() {
  for (const image of images) {
    image.slots = null;
  }
}

export function getImages() {
  return images;
}

// The image that is on the copy in a slot of the deck, if any
export function findImageInSlot(slot) {
  return images.find(({ slots }) => slots?.includes(slot));
}

// The functions below are for changes to the deck, after which setDeckSides has to be called

// Take an image off of some copies. It is removed if there are no others.
export function takeOff(image, removed) {
  image.slots = image.slots.filter((slot) => !removed.includes(slot));
  image.pairCopies = image.slots.length;
  if (image.slots.length === 0) {
    images = images.filter((other) => other !== image);
  }
}

// Put an image on copies in the deck, behind their front or back
export function putOn(image, slots, kept) {
  image.pairedWith = JSON.stringify([kept]);
  image.pairCopies = slots.length;
  image.slots = [...slots];
  include(image);
}

export function makeNewCard(image, copies) {
  Object.assign(image, { pairedWith: null, pairCopies: null, slots: null, copies });
  include(image);
}

// The same, but adds to the copies if there already is such a card
export function makeOneSidedCard(image, copies) {
  const existing = images.find(
    (other) =>
      other !== image &&
      other.pairedWith === null &&
      !findBehind(other) &&
      getPictureKey(other) === getPictureKey(image) &&
      other.trim === image.trim,
  );
  if (existing) {
    existing.copies += copies;
    removeImage(image);
  } else {
    makeNewCard(image, copies);
  }
}

export function removeImage(image) {
  images = images.filter((other) => other !== image);
}

// The image on the back of a card that has another image on its front, if any
export function findBehind(front) {
  return images.find(({ pairedWith }) => pairedWith === front.name);
}

export function findFront(back) {
  return images.find(({ name }) => name === back.pairedWith);
}

// The same for images of the same file, also after refreshing the page
export function getPictureKey({ file }) {
  return `${file.name} ${file.size} ${file.lastModified}`;
}

export function putBehind(image, front) {
  Object.assign(image, { pairedWith: front.name, pairCopies: null, slots: null });
  include(image);
}

function include(image) {
  if (!images.includes(image)) {
    images = [...images, image];
  }
}

// What changes to the deck can affect
export function getUses() {
  return new Map(
    images.map((image) => {
      const { pairedWith, pairCopies, slots, copies } = image;
      return [image, { pairedWith, pairCopies, slots, copies }];
    }),
  );
}

// Undo what happened between two results of getUses, but keep other changes that have been made since
export function restoreUses(before, after) {
  const removed = [...before.keys()].filter((image) => !after.has(image));
  images = [...images.filter((image) => before.has(image) || !after.has(image)), ...removed];

  for (const [image, use] of before) {
    if (JSON.stringify(use) !== JSON.stringify(after.get(image))) {
      Object.assign(image, use);
    }
  }
}

// Show where to change it
export function showImage({ row }) {
  row.scrollIntoView({ block: "nearest", behavior: "smooth" });
  row.classList.remove("found");
  // Restarts the animation
  void row.offsetWidth;
  row.classList.add("found");
}

// Send an image to the server, without using it yet
export async function createImage(original, knownTrim) {
  // A copy, since browsers refuse to read a file that has changed since it was chosen. It is needed again
  // when only some copies of a card are changed, as those become another image.
  const { name: label, type, lastModified } = original;
  const contents = await original.arrayBuffer().catch(() => {
    throw new Error(`Unable to read ${label}. Add it again.`);
  });
  const file = new File([contents], label, { type, lastModified });

  const data = new FormData();
  data.append("image", file);
  const { name, trim } = await request("/custom-images", { method: "POST", body: data });
  const image = {
    file,
    name,
    label,
    url: URL.createObjectURL(file),
    bitmap: await createImageBitmap(file, { resizeHeight: 1000, resizeQuality: "high" }),
    trim: knownTrim ?? trim,
    copies: 1,
    pairedWith: null,
    pairCopies: null,
    slots: null,
  };
  image.row = createRow(image);
  return image;
}

// finish is called with the images once all of them have been added, before they are shown
export async function addImages(files, finish = () => {}) {
  const errors = [];
  const added = [];
  adding += files.length;
  draw();

  for (const file of files) {
    try {
      const image = await createImage(file);
      images = [...images, image];
      added.push(image);
    } catch (error) {
      errors.push(error.message);
    }
    adding -= 1;
    draw();
  }

  finish(added);
  update();
  if (errors.length > 0) {
    // After the preview, which hides the previous error once it has updated
    document.addEventListener("preview-updated", () => showError(errors.join("\n")), { once: true });
  }
}

// Add the images that were saved before the page was refreshed
export async function restoreImages(saved = []) {
  if (saved.length > 0) {
    await addImages(
      saved.map(({ file }) => file),
      (added) => {
        const before = new Map();
        // The same picture can be used by several images
        const unused = [...saved];
        for (const image of added) {
          const index = unused.findIndex((other) => getPictureKey(other) === getPictureKey(image));
          before.set(image, unused.splice(index, 1)[0]);
        }

        // The key of another image is its name, which the server chooses again
        const newNames = new Map([...before].map(([image, { name }]) => [name, image.name]));
        for (const [image, { trim, copies, pairedWith, pairCopies, slots = null }] of before) {
          Object.assign(image, { trim, copies, pairCopies, slots, pairedWith: newNames.get(pairedWith) ?? pairedWith });
          showTrim(image.row.querySelector(".custom-image-edges select"), trim);
        }
      },
    );
  }

  isRestoring = false;
}

document.getElementById("image-input").addEventListener("change", ({ target }) => {
  addImages([...target.files]);
  // So that the same image can be added again
  target.value = "";
});

draw();
