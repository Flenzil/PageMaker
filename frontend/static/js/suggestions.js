import { request } from "./api.js";
import { getCardNames } from "./deck.js";

const DELAY = 80; // Milliseconds after typing

// Those that fit the deck are first
function getNames(query) {
  return request("/card-names", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, deck: getCardNames() }),
  }).catch(() => ({ names: [] }));
}

// Suggests names of cards while typing in input. onChoose is called once one is chosen, and isActive tells
// whether to suggest any.
export function addSuggestions(input, onChoose, isActive = () => true) {
  const list = document.createElement("ul");
  list.id = `${input.id}-suggestions`;
  list.className = "suggestions";
  list.setAttribute("role", "listbox");
  list.setAttribute("aria-label", "Names of cards");
  list.hidden = true;
  input.after(list);

  input.autocomplete = "off";
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-controls", list.id);
  input.setAttribute("aria-expanded", "false");

  let latest = 0;
  let timer;
  let selected = -1;

  function select(index) {
    selected = index;
    for (const [i, option] of [...list.children].entries()) {
      option.setAttribute("aria-selected", i === index);
    }
    if (index === -1) {
      input.removeAttribute("aria-activedescendant");
    } else {
      input.setAttribute("aria-activedescendant", list.children[index].id);
    }
  }

  function show(names) {
    list.replaceChildren(
      ...names.map((name, i) => {
        const option = document.createElement("li");
        option.id = `${list.id}-${i}`;
        option.setAttribute("role", "option");
        option.textContent = name;
        option.addEventListener("click", () => choose(name));
        return option;
      }),
    );
    list.hidden = names.length === 0;
    input.setAttribute("aria-expanded", !list.hidden);
    select(-1);
  }

  function close() {
    clearTimeout(timer);
    latest += 1;
    show([]);
  }

  function choose(name) {
    input.value = name;
    close();
    onChoose();
  }

  async function suggest() {
    const number = ++latest;
    // It is still possible to search without them
    const { names } = await getNames(input.value);
    if (number === latest) {
      show(names);
    }
  }

  input.addEventListener("input", () => {
    clearTimeout(timer);
    if (isActive() && input.value.trim() !== "") {
      timer = setTimeout(suggest, DELAY);
    } else {
      close();
    }
  });
  input.addEventListener("blur", close);
  // Keeps the focus where it is
  list.addEventListener("pointerdown", (event) => event.preventDefault());
  list.addEventListener("mousedown", (event) => event.preventDefault());

  // Before others that listen to the same keys
  input.addEventListener(
    "keydown",
    (event) => {
      const count = list.children.length;
      if (event.key === "Enter" && selected === -1) {
        close();
        return;
      }
      if (count === 0) {
        return;
      }

      if (event.key === "ArrowDown") {
        select(selected === count - 1 ? -1 : selected + 1);
      } else if (event.key === "ArrowUp") {
        select(selected === -1 ? count - 1 : selected - 1);
      } else if (event.key === "Enter") {
        choose(list.children[selected].textContent);
      } else if (event.key === "Escape") {
        close();
      } else {
        return;
      }
      event.preventDefault();
      event.stopImmediatePropagation();
    },
    { capture: true },
  );
}
