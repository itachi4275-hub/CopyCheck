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
    const body = { question: $("question").value, sample: useSample,
      size: Number($("size").value), minWords: Number($("minWords").value) };
    if (!useSample) {
      body.files = await Promise.all(files.map(async f => ({
        name: f.webkitRelativePath.split("/").slice(1).join("/") || f.name,
        data: await toBase64(f)
      })));
    }
    const response = await fetch("/analyze", { method: "POST", body: JSON.stringify(body) });
    if (response.status === 413) throw new Error("These files are too large for the online version. Try fewer or smaller files.");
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

  current = data;
  rows = [...$("pairs").querySelectorAll(".pair")];
  drawHeatmap();
  drawGroups();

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

// ---------- heatmap and copy groups ----------
let current = null;
let rows = [];

function selectPair(i) {
  rows[i].click();
  $("viewer").scrollIntoView({ behavior: "smooth" });
}

function drawHeatmap() {
  const pairs = current.pairs;
  // large classes: show only the 30 files that appear highest in the ranking
  const ranked = [...new Set(pairs.flatMap(p => [p.a, p.b]))];
  const names = current.names.length > 30 ? ranked.slice(0, 30) : current.names;
  $("mapHint").textContent = "Stronger colour means more alike. Click one to see the text." +
    (current.names.length > 30 ? " Showing 30 of " + current.names.length + " files." : "");
  const head = make("tr");
  head.append(make("th"), ...names.map((n, i) => {
    const th = make("th", "", String(i + 1));
    th.title = n;
    return th;
  }));
  const body = names.map((rowName, r) => {
    const tr = make("tr");
    tr.append(make("th", "file", (r + 1) + ". " + rowName));
    names.forEach(colName => {
      const i = pairs.findIndex(p => (p.a === rowName && p.b === colName) || (p.b === rowName && p.a === colName));
      const td = make("td", "", i < 0 ? "-" : Math.round(pairs[i].score) + "%");
      if (i >= 0) {
        td.style.background = "rgba(255, 77, 109, " + (0.08 + 0.92 * pairs[i].score / 100) + ")";
        td.title = rowName + " & " + colName + ": " + pairs[i].score + "%";
        if (pairs[i].htmlA) {
          td.className = "clickable";
          td.onclick = () => selectPair(i);
        }
      }
      tr.append(td);
    });
    return tr;
  });
  $("heatmap").replaceChildren(head, ...body);
}

// files joined by a strong enough pair, directly or through others, form one group
function findGroups(pairs, limit) {
  let groups = [];
  pairs.filter(p => p.score >= limit).forEach(p => {
    const touching = groups.filter(g => g.has(p.a) || g.has(p.b));
    const merged = new Set([p.a, p.b]);
    touching.forEach(g => g.forEach(name => merged.add(name)));
    groups = groups.filter(g => !touching.includes(g));
    groups.push(merged);
  });
  return groups.sort((x, y) => y.size - x.size);
}

function drawGroups() {
  if (!current) return;
  const groups = findGroups(current.pairs, Number($("limit").value));
  $("groups").replaceChildren(...groups.map((g, i) => {
    const box = make("div", "group");
    box.append(make("b", "", "Group " + (i + 1) + " (" + g.size + " files)"),
      ...[...g].sort().map(name => make("span", "chip", name)));
    return box;
  }));
  if (!groups.length) $("groups").append(make("p", "", "No groups at this level."));
}

$("size").oninput = () => $("sizeValue").textContent = $("size").value;
$("minWords").oninput = () => $("minValue").textContent = $("minWords").value;
$("limit").oninput = () => {
  $("limitValue").textContent = $("limit").value;
  drawGroups();
};
