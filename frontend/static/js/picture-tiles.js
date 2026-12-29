import { request } from "./api.js";

export function getThumbnail(id, width) {
  return `https://lh3.googleusercontent.com/d/${encodeURIComponent(id)}=w${width}`;
}

// A picture to choose. The name is shown until it has loaded, or if it can't be.
export function createTile(name, url, onChoose) {
  const tile = document.createElement("button");
  tile.type = "button";
  tile.className = "card-picker-tile";
  tile.dataset.tooltip = name;
  tile.setAttribute("aria-label", name);

  const label = document.createElement("span");
  label.textContent = name;
  const img = document.createElement("img");
  img.alt = "";
  img.loading = "lazy";
  img.referrerPolicy = "no-referrer";
  img.src = url;
  img.addEventListener("error", () => img.remove());

  tile.append(label, img);
  tile.addEventListener("click", onChoose);
  return tile;
}

// Searches on MPCFill, and shows the results in list after the elements in first. onChoose is called with
// the chosen result. With addsBothSides it is explained that this is what it does for two-sided cards.
export class MPCFillSearch {
  constructor(list, status, onChoose, { first = [], onShow = () => {}, addsBothSides = false } = {}) {
    Object.assign(this, { list, status, onChoose, first, onShow, addsBothSides });
    this.latest = 0;
  }

  // Ignore the results of a search that isn't finished
  cancel() {
    this.latest += 1;
  }

  async search(query) {
    const number = ++this.latest;
    this.list.replaceChildren(...this.first);
    if (query.trim() === "") {
      this.status.textContent = "Search for the name of a card.";
      return;
    }

    this.status.textContent = "Searching...";
    let result;
    try {
      result = await request(`/mpcfill/search?${new URLSearchParams({ query })}`);
    } catch (error) {
      if (number === this.latest) {
        this.status.textContent = error.message;
      }
      return;
    }
    if (number !== this.latest) {
      return;
    }

    const { cards, total } = result;
    this.list.replaceChildren(...this.first, ...cards.map((card) => this.createResult(card)));
    if (cards.length === 0) {
      this.status.textContent = "Nothing found. Only whole words are matched, so check the spelling.";
    } else if (total > cards.length) {
      this.status.textContent = `The first ${cards.length} of ${total} images`;
    } else {
      this.status.textContent = `${total} image${total === 1 ? "" : "s"}`;
    }
    if (this.addsBothSides && cards.some((card) => card.other_side)) {
      this.status.textContent += ". Both sides of two-sided cards are added.";
    }
    this.onShow();
  }

  createResult(card) {
    const result = document.createElement("div");
    result.className = "search-result";
    const tile = createTile(card.full_name, getThumbnail(card.id, 400), () => this.onChoose(card));
    tile.dataset.id = card.id;
    const details = document.createElement("span");
    details.textContent = `${card.dpi} DPI, ${card.source}`;
    if (this.addsBothSides && card.is_two_sided) {
      // Whether there is something left to do
      details.textContent += card.other_side ? ", two-sided" : `, only the ${card.side} was found`;
    }
    result.append(tile, details);
    return result;
  }
}
