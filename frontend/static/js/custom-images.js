import { adjustTrim } from "./adjust.js";
import { request, setCustomImages, showError } from "./api.js";

const list = document.getElementById("custom-image-list");
const template = document.getElementById("custom-image-template");
const dropTitle = document.getElementById("image-drop-title");
const dropDetails = document.getElementById("image-drop-details");

// name:   what the server calls it
// label:  its original file name
// url:    to show it with
// backOf: id of a card in the deck or name of another custom image, or null if it is a new card
// copies: only used for new cards, as backs have as many as their front
// trim:   how much to cut off around the card, in mm
// bitmap: smaller version to draw the preview with
let images = [];
let deckCards = [];
let adding = 0;

// The custom image that belongs to the id of a card in the preview, if any
export function findCustomImage(id) {
  return images.find(({ name }) => id === `custom:${name}`);
}

// Cards that image could be the back of
function possibleFronts(image) {
  const taken = new Set(images.filter((other) => other !== image).map(({ backOf }) => backOf));
  const customFronts = images
    .filter((other) => other !== image && other.backOf === null)
    .map(({ name, label }) => ({ id: name, name: label }));

  return [...deckCards, ...customFronts].filter(({ id }) => !taken.has(id));
}

// Returns whether anything had to change
function removeInvalidChoices() {
  let changed = false;
  // Such as when a different deck is chosen, or the front is removed or made into a back itself
  for (const image of images) {
    if (image.backOf !== null && !possibleFronts(image).some(({ id }) => id === image.backOf)) {
      image.backOf = null;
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

function setBackOf(image, backOf, focus) {
  image.backOf = backOf;
  update();
  // The row has been replaced
  list.children[images.indexOf(image)].querySelector(focus).focus();
}

function createRow(image) {
  const row = template.content.cloneNode(true).firstElementChild;
  row.querySelector("img").src = image.url;

  const name = row.querySelector(".custom-image-name");
  name.textContent = image.label;
  name.dataset.tooltip = image.label;

  const copies = row.querySelector(".custom-image-copies input");
  const steps = row.querySelectorAll(".stepper button");
  const updateSteps = () => {
    for (const button of steps) {
      const next = image.copies + Number(button.dataset.step);
      button.disabled = next < Number(copies.min) || next > Number(copies.max);
    }
  };
  const showCopies = () => {
    copies.value = image.copies;
    updateSteps();
  };
  showCopies();
  row.querySelector(".custom-image-copies").hidden = image.backOf !== null;
  for (const button of steps) {
    button.addEventListener("click", () => {
      image.copies += Number(button.dataset.step);
      showCopies();
      notify();
    });
  }
  copies.addEventListener("input", () => {
    // Keep the last number that was valid while typing
    if (copies.value !== "" && copies.checkValidity()) {
      image.copies = copies.valueAsNumber;
      updateSteps();
      notify();
    }
  });
  copies.addEventListener("change", showCopies);

  const edges = row.querySelector(".custom-image-edges select");
  edges.setAttribute("aria-label", `Edges of ${image.label}`);
  showTrim(edges, image.trim);
  edges.addEventListener("change", () => chooseTrim(edges, image));

  const fronts = possibleFronts(image);
  const use = row.querySelector(".custom-image-use");
  use.setAttribute("aria-label", `Use ${image.label} as`);
  for (const radio of use.querySelectorAll("input")) {
    const isBack = radio.value === "back";
    radio.name = `use-${image.name}`;
    radio.checked = isBack === (image.backOf !== null);
    radio.disabled = isBack && fronts.length === 0;
    radio.addEventListener("change", () => {
      setBackOf(image, isBack ? fronts[0].id : null, isBack ? ".custom-image-front" : ".custom-image-use input");
    });
  }

  const front = row.querySelector(".custom-image-front");
  front.setAttribute("aria-label", `Card that ${image.label} is the back of`);
  front.append(...fronts.map(({ id, name }) => new Option(name, id)));
  front.value = image.backOf ?? "";
  front.hidden = image.backOf === null;
  front.addEventListener("change", () => setBackOf(image, front.value, ".custom-image-front"));

  const removeButton = row.querySelector(".custom-image-remove");
  removeButton.setAttribute("aria-label", `Remove ${image.label}`);
  removeButton.addEventListener("click", () => {
    images = images.filter((other) => other !== image);
    URL.revokeObjectURL(image.url);
    update();
  });

  return row;
}

function draw() {
  list.replaceChildren(...images.map(createRow));
  list.hidden = images.length === 0;
  document.getElementById("controls").classList.toggle("has-images", images.length > 0);

  if (adding > 0) {
    dropTitle.textContent = `Adding ${adding} image${adding === 1 ? "" : "s"}...`;
  } else {
    dropTitle.textContent = images.length > 0 ? "Add more images" : "Drop your own images here";
  }
  dropDetails.hidden = images.length > 0 || adding > 0;
}

// Use changes that don't affect what can be chosen, so that the list doesn't need to be drawn again
function notify() {
  setCustomImages(
    images.map(({ name, backOf, copies, trim }) => ({
      file_name: name,
      back_of: backOf,
      copies,
      trim,
    })),
  );
  document.dispatchEvent(new Event("custom-images-changed"));
}

function update() {
  removeInvalidChoices();
  draw();
  notify();
}

export function setDeckCards(cards) {
  if (JSON.stringify(cards) === JSON.stringify(deckCards)) {
    return;
  }

  deckCards = cards;
  const changed = removeInvalidChoices();
  draw();
  if (changed) {
    notify();
  }
}

export async function addImages(files) {
  const errors = [];
  adding += files.length;
  draw();

  for (const file of files) {
    try {
      const data = new FormData();
      data.append("image", file);
      const { name, trim } = await request("/custom-images", { method: "POST", body: data });
      const bitmap = await createImageBitmap(file, { resizeHeight: 1000, resizeQuality: "high" });
      images.push({ name, label: file.name, url: URL.createObjectURL(file), bitmap, backOf: null, copies: 1, trim });
    } catch (error) {
      errors.push(error.message);
    }
    adding -= 1;
    draw();
  }

  update();
  if (errors.length > 0) {
    // After the preview, which hides the previous error once it has updated
    document.addEventListener("preview-updated", () => showError(errors.join("\n")), { once: true });
  }
}

document.getElementById("image-input").addEventListener("change", ({ target }) => {
  addImages([...target.files]);
  // So that the same image can be added again
  target.value = "";
});

draw();
