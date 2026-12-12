export function el(tag, classes = "", text) {
  const node = document.createElement(tag);
  if (classes) node.className = classes;
  if (text !== undefined) node.textContent = text;
  return node;
}

const paths = {
  plus: "M12 5v14M5 12h14",
  close: "M6 6l12 12M6 18 18 6",
  search: "M17 17l4 4M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0Z",
  refresh: "M20 5v5h-5M4 19v-5h5m-4.9-4a8 8 0 0 1 15.4-1.6l.5 1.6M4 14l.5 1.6A8 8 0 0 0 20 14",
  right: "M9 6l6 6-6 6",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  check: "m5 12 4 4L19 6",
  eye: "M2 12Q12 -3 22 12 12 27 2 12Zm13 0a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z",
  eyeOff: "M3 3l18 18M10 5q7-1 12 7l-3 4m-3 2Q8 21 2 12l4-5m4 3a3 3 0 0 0 4 4",
  logout: "M10 4H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h5m-1-8h12m-5-5 5 5-5 5",
  user: "M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21a8 7 0 0 1 16 0",
  lock: "M7 10V8a5 5 0 0 1 10 0v2M5 10h14v11H5zm7 4v3",
  box: "M3 7l9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5m-9 5v10M7.5 4.5l9 5v3",
  clock: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 7v5l3 2",
  file: "M6 2h8l5 5v15H5V2zm8 0v6h5M9 12h6m-6 4h6",
};

export function icon(name, size = 20) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const path = document.createElementNS(ns, "path");
  for (const [key, value] of Object.entries({
    viewBox: "0 0 24 24", width: size, height: size, fill: "none", stroke: "currentColor",
    "stroke-width": 1.8, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": true,
  })) svg.setAttribute(key, value);
  path.setAttribute("d", paths[name]);
  svg.append(path);
  return svg;
}

export function brand() {
  const wordmark = el("div", "brand", "WildBurny");
  const image = el("img");
  image.src = "/assets/mark.svg";
  image.alt = "";
  image.width = image.height = 34;
  wordmark.prepend(image);
  return wordmark;
}
