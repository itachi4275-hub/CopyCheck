const $ = id => document.getElementById(id);

$("folder").onchange = () => {
  $("chosen").textContent = $("folder").files.length + " files selected";
};

// turn a file into text that can be sent to Python
function toBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(",")[1] || "");
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

async function analyze(useSample) {
  const files = [...$("folder").files];
  if (!useSample && files.length === 0) {
    $("status").textContent = "Please choose a folder first.";
    return;
  }
  $("status").textContent = "Analyzing...";
  $("results").hidden = true;
  try {
    const body = { question: $("question").value, sample: useSample };
    if (!useSample) {
      body.files = await Promise.all(files.map(async f => ({
        name: f.webkitRelativePath.split("/").slice(1).join("/") || f.name,
        data: await toBase64(f)
      })));
    }
    const response = await fetch("/analyze", { method: "POST", body: JSON.stringify(body) });
    const data = await response.json();
    if (data.error) throw new Error(data.error);
    show(data);
    $("status").textContent = "Done.";
  } catch (error) {
    $("status").textContent = "Something went wrong: " + error.message;
  }
}

// create an element with a class and plain text (safe for any file name)
function make(tag, className, text) {
  const el = document.createElement(tag);
  el.className = className || "";
  el.textContent = text || "";
  return el;
}

function level(score) {
  return score >= 40 ? "high" : score >= 15 ? "medium" : "low";
}

function show(data) {
  $("results").hidden = false;
  $("viewer").hidden = true;

  const top = data.pairs.length ? data.pairs[0].score + "%" : "-";
  $("stats").replaceChildren(...[
    [data.files, "files compared"], [data.pairs.length, "pairs checked"],
    [top, "highest similarity"], [data.skipped.length, "files not scored"]
  ].map(([value, label]) => {
    const card = make("div", "card");
    card.append(make("b", "", String(value)), make("span", "", label));
    return card;
  }));

  $("pairs").replaceChildren(...data.pairs.map((p, i) => {
    const row = make("button", "pair " + level(p.score));
    const bar = make("span", "bar");
    const fill = make("i");
    fill.style.width = p.score + "%";
    bar.append(fill);
    row.append(make("span", "", "#" + (i + 1)), make("span", "name", p.a + "  &  " + p.b),
      bar, make("b", "", p.score + "%"), make("span", "badge " + level(p.score), level(p.score)));
    row.disabled = !p.htmlA;
    row.onclick = () => open(p, row);
    return row;
  }));
  if (!data.pairs.length) $("pairs").textContent = "Need at least 2 long enough files.";

  $("skipped").replaceChildren(...data.skipped.map(s => make("li", "", s.name + ": " + s.reason)));
  if (!data.skipped.length) $("skipped").append(make("li", "", "None"));

  const first = $("pairs").querySelector(".pair:not(:disabled)");
  if (first) first.click();
}

function open(pair, row) {
  document.querySelectorAll(".pair").forEach(r => r.classList.remove("active"));
  row.classList.add("active");
  $("viewer").hidden = false;
  $("nameA").textContent = pair.a;
  $("nameB").textContent = pair.b;
  $("textA").innerHTML = pair.htmlA;   // already escaped by Python
  $("textB").innerHTML = pair.htmlB;
}

$("run").onclick = () => analyze(false);
$("sample").onclick = () => analyze(true);
