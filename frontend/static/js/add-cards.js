import { request } from "./api.js";
import { addCards, countUses, edit, hasDeck, knowPicture, startDeck } from "./deck.js";
import { MPCFillSearch } from "./picture-tiles.js";
import { addSuggestions } from "./suggestions.js";

const dialog = document.getElementById("add-cards");
const input = document.getElementById("add-cards-search");
const list = document.getElementById("add-cards-list");
const status = document.getElementById("add-cards-status");

// Shows how many there are of each result
function showCopies() {
  for (const tile of list.querySelectorAll(".card-picker-tile")) {
    const copies = countUses(tile.dataset.id);
    if (copies > 0) {
      tile.dataset.copies = `×${copies}`;
    } else {
      delete tile.dataset.copies;
    }
  }
}

let starting = null;

async function addCard(card) {
  if (!hasDeck()) {
    // Only once, also if several cards are chosen meanwhile
    starting ??= request("/mpcfill/cardback").finally(() => {
      starting = null;
    });
    try {
      const { id } = await starting;
      if (!hasDeck()) {
        startDeck(id);
      }
    } catch (error) {
      status.textContent = error.message;
      return;
    }
  }

  // Both sides of a two-sided card, whichever was chosen
  const other = card.other_side;
  const [front, back] = other && card.side === "back" ? [other, card] : [card, other];
  knowPicture(front);
  if (back) {
    knowPicture(back);
  }
  edit(() => addCards(front.id, 1, back?.id));
  showCopies();
}

const results = new MPCFillSearch(list, status, addCard, { onShow: showCopies, addsBothSides: true });
addSuggestions(input, () => results.search(input.value));

document.getElementById("add-cards-button").addEventListener("click", () => {
  showCopies();
  dialog.showModal();
  input.select();
});
document.getElementById("add-cards-form").addEventListener("submit", (event) => {
  event.preventDefault();
  results.search(input.value);
});
document.getElementById("add-cards-done").addEventListener("click", () => dialog.close());
dialog.addEventListener("pointerdown", (event) => {
  // Next to it, which counts as the dialog itself
  const { left, right, top, bottom } = dialog.getBoundingClientRect();
  const isInside = event.clientX >= left && event.clientX <= right && event.clientY >= top && event.clientY <= bottom;
  if (event.target === dialog && !isInside) {
    dialog.close();
  }
});
