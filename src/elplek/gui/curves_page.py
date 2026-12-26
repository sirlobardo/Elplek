"""The graph of the relay curves as a web page, where the pointer reads the times.

The page is one file that needs neither the internet nor pyplek. It has the points of the
curves and interpolates between them as `SldRelayCharacteristic.time` does.
"""

from __future__ import annotations

import json
from html import escape
from typing import Any

from .language import current, tr

_PAGE = """<!DOCTYPE html>
<html lang="@LANGUAGE@">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>@TITLE@</title>
<style>
* { box-sizing: border-box; }
body { margin: 0; padding: 12px 16px; height: 100vh; display: flex; flex-direction: column;
  background: white; color: #191919; font: 13px/1.4 "Segoe UI", system-ui, sans-serif; }
h1 { margin: 0; font-size: 16px; font-weight: 600; }
p { margin: 0 0 8px; color: #666666; }
main { flex: 1; min-height: 0; display: flex; gap: 12px; }
#graph { flex: 1; min-width: 0; min-height: 260px; position: relative; }
svg { display: block; }
#graph > svg { position: absolute; inset: 0; width: 100%; height: 100%; touch-action: none; }
#graph > svg:focus-visible { outline: 2px solid #257DE0; }
svg text { font-size: 12px; fill: #666666; }
svg text.time { font-weight: 600; fill: #191919; stroke: white; stroke-width: 4px;
  paint-order: stroke; }
#legend { overflow: auto; display: flex; flex-direction: column; gap: 2px; }
#legend button { display: flex; align-items: center; gap: 8px; padding: 3px 8px; border: 0;
  border-radius: 4px; background: none; color: inherit; font: inherit; text-align: left;
  white-space: nowrap; cursor: pointer; }
#legend button:hover { background: #EEF0F4; }
#legend button[aria-pressed="false"] { color: #666666; text-decoration: line-through; }
#legend button[aria-pressed="false"] svg { opacity: 0.25; }
#readings { position: absolute; padding: 5px 8px; border: 1px solid #D5DAE1; border-radius: 4px;
  background: rgba(255, 255, 255, 0.94); pointer-events: none; white-space: nowrap; }
#readings td { padding: 0 0 0 10px; text-align: right; }
#readings td:first-child { padding: 0; }
#readings td:nth-child(2) { text-align: left; padding-left: 6px; }
#readings td:last-child { color: #666666; }
[hidden] { display: none; }
@media (max-width: 600px) {
  main { flex-direction: column; }
  #legend { flex-direction: row; flex-wrap: wrap; max-height: 30vh; }
}
</style>
</head>
<body>
<h1>@TITLE@</h1>
<p>@HELP@</p>
<main>
<div id="graph"><svg tabindex="0" role="img" aria-label="@CURVES@"></svg>
<div id="readings" hidden></div></div>
<div id="legend"></div>
</main>
<script id="data" type="application/json">@DATA@</script>
<script>
"use strict";
const data = JSON.parse(document.getElementById("data").textContent);
const graph = document.getElementById("graph"), svg = graph.querySelector("svg");
const box = document.getElementById("readings"), legend = document.getElementById("legend");
const hidden = new Set();
const [i1, i2] = data.currents, [t1, t2] = data.times;
let area, over, pointed = null;  // the power of ten of the current that is read

function add(parent, name, attributes, text) {
  const item = document.createElementNS("http://www.w3.org/2000/svg", name);
  for (const key in attributes) item.setAttribute(key, attributes[key]);
  if (text !== undefined) item.textContent = text;
  return parent.appendChild(item);
}
const across = current =>
  area.x + (Math.log10(Math.max(current, 1e-9)) - i1) / (i2 - i1) * area.w;
const down = time =>
  area.y + area.h - (Math.log10(Math.max(time, 1e-9)) - t1) / (t2 - t1) * area.h;
const digits = (value, count) => String(Number(value.toPrecision(count)));
function amperes(value) {
  for (const [size, unit] of [[1e6, "MA"], [1e3, "kA"]])
    if (value >= size) return digits(value / size, 4) + " " + unit;
  return digits(value, 4) + " A";
}
function timeAt(points, current) {
  for (let n = points.length - 1; n > 0; n--) {
    const [a, ta] = points[n - 1], [b, tb] = points[n];
    if (a <= current && current <= b) {
      const share = Math.log(current / a) / Math.log(b / a);
      const time = current === b || a === b || ta === tb ? tb : ta * Math.pow(tb / ta, share);
      return time < data.longest ? time : null;
    }
  }
  return null;
}
const shown = () => data.curves.filter((_, number) => !hidden.has(number));
const path = points =>
  "M" + points.map(([i, t]) => across(i).toFixed(2) + " " + down(t).toFixed(2)).join("L");

function draw() {
  const width = graph.clientWidth, height = graph.clientHeight;
  area = {x: 52, y: 12, w: Math.max(width - 72, 1), h: Math.max(height - 58, 1)};
  svg.replaceChildren();
  const clip = add(add(svg, "clipPath", {id: "area"}), "rect", {});
  for (const [key, value] of [["x", area.x], ["y", area.y], ["width", area.w],
    ["height", area.h]]) clip.setAttribute(key, value);
  const right = area.x + area.w, bottom = area.y + area.h;
  for (const [color, tens] of [["#EEF0F4", [2, 3, 4, 5, 6, 7, 8, 9]], ["#D5DAE1", [1]]]) {
    let lines = "";
    for (const digit of tens) {
      for (let n = i1; n <= i2; n++) {
        const x = across(digit * 10 ** n);
        if (x <= right + 0.5) lines += `M${x} ${area.y}V${bottom}`;
      }
      for (let n = t1; n <= t2; n++) {
        const y = down(digit * 10 ** n);
        if (y >= area.y - 0.5) lines += `M${area.x} ${y}H${right}`;
      }
    }
    add(svg, "path", {d: lines, stroke: color, fill: "none"});
  }
  for (let n = i1; n <= i2; n++) {
    const [power, unit] = n >= 6 ? [n - 6, "M"] : n >= 3 ? [n - 3, "k"] : [n, ""];
    add(svg, "text", {x: across(10 ** n), y: bottom + 17, "text-anchor": "middle"},
      digits(10 ** power, 1) + unit);
  }
  for (let n = t1; n <= t2; n++)
    add(svg, "text", {x: area.x - 6, y: down(10 ** n) + 4, "text-anchor": "end"},
      digits(10 ** n, 1));
  add(svg, "text", {x: area.x + area.w / 2, y: bottom + 38, "text-anchor": "middle"},
    data.across);
  const middle = area.y + area.h / 2;
  add(svg, "text", {x: 12, y: middle, "text-anchor": "middle",
    transform: `rotate(-90 12 ${middle})`}, data.down);

  const lines = add(svg, "g", {"clip-path": "url(#area)", fill: "none"});
  for (const curve of shown())
    if (curve.trace.length)
      add(lines, "path", {d: path(curve.trace), stroke: curve.color, "stroke-opacity": 0.5});
  for (const curve of shown())
    add(lines, "path", {d: path(curve.points), stroke: curve.color, "stroke-width": curve.width,
      "stroke-dasharray": curve.dashes, "stroke-linejoin": "round"});
  for (const curve of shown())
    if (curve.frequent.length)
      add(lines, "path", {d: path(curve.frequent), stroke: curve.color, "stroke-width": 1.2,
        "stroke-dasharray": curve.dashes, "stroke-linejoin": "round"});
  const acting = shown().filter(curve => curve.acts), taken = [];
  for (const curve of acting) {
    const x = across(curve.acts[0]), y = down(curve.acts[1]);
    if (x < area.x - 1 || x > right + 1 || y < area.y - 1 || y > bottom + 1) continue;
    add(svg, "circle", {cx: x, cy: y, r: 5.5, fill: curve.color, stroke: "white",
      "stroke-width": 2});
    if (acting.length > 8) continue;
    const left = x + 60 > right;
    let at = y - 8;
    while (taken.some(([a, b]) => Math.abs(a - x) < 60 && Math.abs(b - at) < 15)) at -= 15;
    taken.push([x, at]);
    add(svg, "text", {x: x + (left ? -9 : 9), y: at, "text-anchor": left ? "end" : "start",
      "class": "time"}, digits(curve.acts[1], 3) + " s");
  }
  over = add(svg, "g", {});
  read();
}

function sample(curve) {
  const line = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  line.setAttribute("width", 22);
  line.setAttribute("height", 10);
  add(line, "path", {d: "M0 5H22", stroke: curve.color, "stroke-width": 2,
    "stroke-dasharray": curve.dashes});
  return line;
}

function read() {
  over.replaceChildren();
  box.hidden = pointed === null;
  if (pointed === null) return;
  const current = 10 ** pointed, x = across(current);
  add(over, "path", {d: `M${x} ${area.y}V${area.y + area.h}`, stroke: "#666666"});
  const found = shown().map(curve => [curve, timeAt(curve.points, current)])
    .filter(([, time]) => time !== null).sort((a, b) => a[1] - b[1]);
  const title = document.createElement("strong"), table = document.createElement("table");
  title.textContent = amperes(current);
  table.style.borderSpacing = "0";
  let before = null;
  for (const [curve, time] of found) {
    const y = down(time);
    if (y >= area.y && y <= area.y + area.h)
      add(over, "circle", {cx: x, cy: y, r: 4, fill: curve.color, stroke: "white",
        "stroke-width": 1.5});
    const row = table.insertRow();
    row.insertCell().append(sample(curve));
    for (const text of [curve.name, digits(time, 3) + " s",
      before === null ? "" : "+" + (time - before).toFixed(2)])
      row.insertCell().textContent = text;  // with the time after the relay before it
    before = time;
  }
  box.replaceChildren(title, table);
  const left = x + 12 + box.offsetWidth > area.x + area.w ? x - 12 - box.offsetWidth : x + 12;
  box.style.left = Math.max(left, 0) + "px";
  box.style.top = area.y + 8 + "px";
}

function point(event) {
  const place = svg.getBoundingClientRect();
  const x = event.clientX - place.left - area.x, y = event.clientY - place.top - area.y;
  const within = x >= 0 && x <= area.w && y >= 0 && y <= area.h;
  pointed = within ? i1 + x / area.w * (i2 - i1) : null;
  read();
}
svg.addEventListener("pointermove", point);
svg.addEventListener("pointerdown", point);
svg.addEventListener("pointerleave", event => {
  if (event.pointerType === "touch") return;  // the reading stays after the finger
  pointed = null;
  read();
});
svg.addEventListener("keydown", event => {
  const step = {ArrowLeft: -1, ArrowRight: 1}[event.key];
  if (event.key === "Escape") pointed = null;
  else if (step === undefined) return;
  else if (pointed === null) pointed = (i1 + i2) / 2;
  else pointed = Math.min(Math.max(pointed + step * (event.shiftKey ? 0.1 : 0.01), i1), i2);
  event.preventDefault();
  read();
});
data.curves.forEach((curve, number) => {
  const button = document.createElement("button");
  button.append(sample(curve), curve.name);
  button.setAttribute("aria-pressed", "true");
  button.addEventListener("click", () => {
    if (!hidden.delete(number)) hidden.add(number);
    button.setAttribute("aria-pressed", String(!hidden.has(number)));
    draw();
  });
  legend.append(button);
});
new ResizeObserver(draw).observe(graph);
draw();
</script>
</body>
</html>
"""


def curves_page(title: str, data: dict[str, Any]) -> str:
    """The page with the curves, which `elplek.gui.curves.CurveChart.write` describes."""
    # "<" would let a label end the script element
    text = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    before, _, after = _PAGE.partition("@DATA@")
    for mark, value in (
        ("@LANGUAGE@", {"pt": "pt-BR"}.get(current(), "en")),
        ("@HELP@", tr("Move the pointer over the graph to read the times. "
                      "Click a name to hide or show its curve.")),
        ("@CURVES@", tr("Time-current curves of the relays")),
        ("@TITLE@", title),
    ):  # fmt: skip
        before = before.replace(mark, escape(value))
    return before + text + after
