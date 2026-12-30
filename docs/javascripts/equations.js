// Draws the equations, which pymdownx.arithmatex leaves in LaTeX between \( \) or \[ \].
document$.subscribe(() => {
  if (typeof katex === "undefined") return; // not loaded: the LaTeX stays readable
  document.querySelectorAll(".arithmatex").forEach((element) => {
    const text = element.textContent.trim();
    if (!/^\\[([]/.test(text)) return; // drawn already
    katex.render(text.slice(2, -2), element, {
      displayMode: text.startsWith("\\["),
      throwOnError: false,
    });
  });
});
