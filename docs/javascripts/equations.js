// Draws the equations, which pymdownx.arithmatex leaves in LaTeX between \( \) or \[ \].
// Without KaTeX, as when its server cannot be reached, they are written on one line: a/b.

const SIGNS = {
  alpha: "α", beta: "β", varphi: "φ", pi: "π", Omega: "Ω", circ: "°", cos: " cos",
  cdot: " · ", times: " × ", le: " ≤ ", ge: " ≥ ", angle: "∠ ",
  qquad: "\u2003\u2003", ",": " ", " ": " ", left: "", right: "",
};
const OPERATORS = { "+": " + ", "-": " − ", "=": " = ", "<": " &lt; ", ">": " &gt; ", ",": ", " };

function onOneLine(latex) {
  let at = 0;

  // What an index, an exponent or a command applies to: a group in braces or one sign.
  function argument() {
    while (latex[at] === " ") at++;
    if (latex[at] === "{") {
      at++;
      return sequence();
    }
    if (latex[at] === "\\") return { text: command().trim(), parts: 1 };
    const sign = latex[at++];
    return { text: sign === "-" ? "−" : sign, parts: 1 };
  }

  const enclosed = ({ text, parts }) => (parts > 1 ? `(${text})` : text);

  function command() {
    const name = /^\\([A-Za-z]+|.)/.exec(latex.slice(at))[1];
    at += name.length + 1;
    if (name === "frac" || name === "dfrac") {
      const above = enclosed(argument());
      return `${above}/${enclosed(argument())}`;
    }
    if (name === "sqrt") return `√${enclosed(argument())}`;
    if (name === "text") return argument().text;
    return SIGNS[name] ?? name;
  }

  // Up to the closing sign; parts tells whether a fraction needs parentheses around it.
  function sequence(end = "}") {
    let text = "";
    let parts = 0;
    while (at < latex.length && latex[at] !== end) {
      const sign = latex[at];
      const number = /^[\d.]+/.exec(latex.slice(at));
      if (/\s/.test(sign)) {
        at++;
      } else if (sign === "_" || sign === "^") {
        at++;
        const { text: small } = argument();
        const tag = sign === "_" ? "sub" : "sup";
        text += small === "°" ? small : `<${tag}>${small}</${tag}>`;
      } else if (sign === "'") {
        const primes = /^'+/.exec(latex.slice(at))[0].length;
        at += primes;
        text += primes === 2 ? "″" : "′".repeat(primes);
      } else if (sign === "(") {
        at++;
        text += `(${sequence(")").text})`;
        parts++;
      } else if (number) {
        at += number[0].length;
        text += number[0];
        parts++;
      } else if (sign === "\\") {
        text += command();
        parts++;
      } else {
        at++;
        text += text === "" && sign === "-" ? "−" : OPERATORS[sign] ?? sign;
        parts++;
      }
    }
    at++;
    return { text: text.replace(/ {2,}/g, " ").trim(), parts };
  }

  return sequence().text;
}

document$.subscribe(() => {
  document.querySelectorAll(".arithmatex").forEach((element) => {
    const text = element.textContent.trim();
    if (!/^\\[([]/.test(text)) return; // drawn already
    const latex = text.slice(2, -2);
    const displayMode = text.startsWith("\\[");
    if (typeof katex !== "undefined") {
      katex.render(latex, element, { displayMode, throwOnError: false });
    } else {
      element.innerHTML = onOneLine(latex);
      // the theme sets the parts of an .arithmatex block apart
      element.className = displayMode ? "equation-line" : "";
    }
  });
});
