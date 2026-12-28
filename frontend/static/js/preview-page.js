import { hasDeck, sendForm, showError } from "./api.js";
import { findCustomImage, setDeckCards } from "./custom-images.js";

const preview = document.getElementById("preview");
const pageName = document.getElementById("preview-page-name");
const previousButton = document.getElementById("previous-page");
const nextButton = document.getElementById("next-page");
const submitButton = document.getElementById("submit-button");
const deckDetails = document.getElementById("deck-details");

let pages = [];
let currentPage = 0;
let latestUpdate = 0;
let timer;

function setPosition(element, position) {
  for (const [property, percentage] of Object.entries(position)) {
    element.style[property] = `${percentage}%`;
  }
}

function imageUrl(id) {
  if (id === "example") {
    return preview.dataset.exampleImage;
  }
  // Otherwise small versions of the images, straight from Google Drive
  return findCustomImage(id)?.url ?? `https://lh3.googleusercontent.com/d/${encodeURIComponent(id)}=w400`;
}

function createCard({ id, name, left, top, width, height, image, crop_marks: cropMarks }) {
  const card = document.createElement("div");
  card.className = "preview-card";
  card.title = findCustomImage(id)?.label ?? name;
  setPosition(card, { left, top, width, height });

  const bleed = document.createElement("div");
  bleed.className = "preview-bleed";

  // Shown until the image has loaded, or if it can't be
  const label = document.createElement("span");
  label.className = "preview-card-name";
  label.textContent = card.title;

  const img = document.createElement("img");
  img.alt = "";
  img.referrerPolicy = "no-referrer";
  img.src = imageUrl(id);
  img.addEventListener("load", () => label.remove());
  img.addEventListener("error", () => img.remove());
  setPosition(img, image);

  bleed.append(label, img);
  card.append(bleed);

  if (cropMarks && cropMarks.width > 0) {
    for (const horizontal of ["left", "right"]) {
      for (const vertical of ["top", "bottom"]) {
        const mark = document.createElement("div");
        mark.className = `crop-mark ${horizontal} ${vertical}`;
        setPosition(mark, {
          [horizontal]: cropMarks.left,
          [vertical]: cropMarks.top,
          width: cropMarks.width,
        });
        card.append(mark);
      }
    }
  }

  return card;
}

function drawPage() {
  currentPage = Math.max(0, Math.min(currentPage, pages.length - 1));
  const page = pages[currentPage];

  preview.replaceChildren(...page.cards.map(createCard));
  pageName.textContent = hasDeck() ? `Page ${page.name}` : "Example";
  previousButton.disabled = currentPage === 0;
  nextButton.disabled = currentPage === pages.length - 1;
}

function updateBrightness() {
  preview.style.setProperty("--brightness", document.getElementById("brightness-adjust-slider").value);
}

export async function updatePreview() {
  const update = ++latestUpdate;
  updateBrightness();

  try {
    const { pages: newPages, deck } = await sendForm("/preview");
    if (update !== latestUpdate) {
      // The options have been changed again since
      return;
    }

    pages = newPages;
    drawPage();
    showError(null);
    submitButton.disabled = !deck;

    if (deck) {
      setDeckCards(deck.fronts);
      const sheets = `${deck.sheets} page${deck.sheets === 1 ? "" : "s"}`;
      deckDetails.textContent = `${deck.cards} card${deck.cards === 1 ? "" : "s"} on ${sheets}`;
    }
  } catch (error) {
    if (update === latestUpdate) {
      showError(error.message);
      submitButton.disabled = true;
    }
  }

  if (update === latestUpdate) {
    document.dispatchEvent(new Event("preview-updated"));
  }
}

document.addEventListener("custom-images-changed", updatePreview);

export function showFirstPage() {
  currentPage = 0;
}

function turnPage(step) {
  currentPage += step;
  drawPage();
}

previousButton.addEventListener("click", () => turnPage(-1));
nextButton.addEventListener("click", () => turnPage(1));

// Sliders send many events while being dragged
document.getElementById("input-form").addEventListener("input", () => {
  updateBrightness();
  clearTimeout(timer);
  timer = setTimeout(updatePreview, 50);
});

updatePreview();
