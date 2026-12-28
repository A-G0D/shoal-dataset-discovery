"use strict";
const $ = (selector) => document.querySelector(selector);
const esc = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const fmt = (value) => value.toLocaleString("en-US");
const paths = {
  plus: "M12 5v14M5 12h14",
  transfer: "M3 7h17l-4-4m5 14H4l4 4",
  back: "M20 12H4l7-7M4 12l7 7",
  grid: "M3 4h18v16H3zM3 9h18M3 14h18M9 9v11",
  columns: "M3 4h18v16H3zM9 4v16M15 4v16",
  rows: "M3 4h18v16H3zM3 9h18M3 15h18",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6",
  refresh: "M20 10a8 8 0 1 0-1 7M20 4v6h-6",
  similarity:
    "M11 7l2-2a5 5 0 0 1 7 7l-4 4a5 5 0 0 1-7-1M13 17l-2 2a5 5 0 0 1-7-7l4-4a5 5 0 0 1 7 1",
  history: "M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v6l4 2",
  branch:
    "M5 8a3 3 0 1 1 .01 0M5 16a3 3 0 1 0 .01 0M18 8a3 3 0 1 1 .01 0M5 8v8M18 8q0 5-6 5H5",
  copy: "M9 9h11v12H9zM5 15H3V3h11v2",
  close: "M5 5l14 14M5 19 19 5",
  arrow: "M5 12h14l-6-6M19 12l-6 6",
  download: "M12 3v12l-5-5M12 15l5-5M4 16v5h16v-5",
  db: "M3 6a9 3 0 1 0 18 0 9 3 0 1 0-18 0M3 6v12a9 3 0 0 0 18 0V6M3 12a9 3 0 0 0 18 0",
};
function icon(key, size = 17) {
  return `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[key]}"/></svg>`;
}
// Decorative bathymetric contours. No geographic or data encoding.
function chart() {
  let contours = "";
  for (let i = 0; i < 26; i++) {
    let points = [];
    for (let j = 0; j <= 160; j++) {
      let a = (Math.PI * j) / 80,
        r =
          7 +
          i * 6.6 +
          Math.sin(3 * a + i / 12) * (4 + i * 0.76) +
          Math.cos(5 * a) * i * 0.36;
      points.push(
        `${(188 + 1.27 * r * Math.cos(a)).toFixed(1)},${(79 + 0.75 * r * Math.sin(a + 0.35)).toFixed(1)}`,
      );
    }
    contours += `<polyline points="${points.join(" ")}" stroke="${i % 5 === 0 ? "#77afa7" : "#b0d4cc"}"/>`;
  }
  return `<svg class="chart" aria-hidden="true" viewBox="0 0 310 162" fill="none"><defs>
    <radialGradient id="fade"><stop offset="55%" stop-color="white"/><stop offset="100%" stop-color="white" stop-opacity="0"/></radialGradient>
    <mask id="shore"><rect width="310" height="162" fill="url(#fade)"/></mask></defs>
    <g mask="url(#shore)" stroke-width=".85">${contours}
    <path d="M40 0v160M95 0v160M150 0v160M205 0v160M260 0v160M0 28h310M0 80h310M0 132h310" stroke="#86aca8" stroke-dasharray="2 4"/></g>
    <path d="M57 110L122 66L190 88L258 39" stroke="#006e62" stroke-dasharray="4 4"/>
    <g fill="#006e62" stroke="white" stroke-width="2"><circle cx="57" cy="110" r="5"/><circle cx="122" cy="66" r="5"/><circle cx="258" cy="39" r="5"/></g>
    <circle cx="190" cy="88" r="13" fill="#fff1de" stroke="#ed713c"/><circle cx="190" cy="88" r="6" fill="#ed713c"/></svg>`;
}
const art = chart();
let active,
  tab = 0,
  field = 0,
  searchId = 0,
  viewId = 0,
  pageId = 0,
  timer;
const modal = $("#modal");
function toast(message) {
  $("#toast").hidden = false;
  $("#toast").textContent = message;
  clearTimeout(timer);
  timer = setTimeout(() => ($("#toast").hidden = true), 3500);
}
async function api(path, payload) {
  const res = await fetch(
    "/api/" + path,
    payload
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }
      : {},
  );
  const data = await res.json();
  if (!res.ok) throw Error(data.error || "Request failed.");
  return data;
}
function items(list, attr = "open") {
  return list
    .map(
      (
        d,
      ) => `<button class="item" data-${attr}="${d.id}" aria-current="${attr === "open" && d.id === active?.id}">
    <span class="tile">${icon("grid", 19)}</span><span class="caption"><b title="${esc(d.title)}">${esc(d.title)}</b>
    <small>${fmt(d.rows)} rows &nbsp;·&nbsp; ${d.width} columns</small></span><span class="rev">v${d.rev}</span></button>`,
    )
    .join("");
}
async function search(offset = 0, select = true) {
  const token = ++searchId,
    q = $("#search").value.trim();
  const nav = $("#results");
  if (select) ++viewId;
  try {
    const list = await api(
      "search?q=" + encodeURIComponent(q) + "&offset=" + offset,
    );
    if (token !== searchId) return;
    $("#total").textContent = fmt(list.total);
    if (!offset) {
      nav.innerHTML = "";
      nav.scrollTop = 0;
    }
    $("#more")?.remove();
    const next = offset + list.items.length;
    nav.insertAdjacentHTML(
      "beforeend",
      items(list.items) +
        (next < list.total
          ? `<button id="more" data-more="${next}">Load more</button>`
          : ""),
    );
    if (!list.total) {
      nav.innerHTML = `<div class="empty">${q ? "No matches. Try a different term." : "Your catalog is empty."}</div>`;
      if (select) {
        active = null;
        ++pageId;
        $("#detail").innerHTML =
          `<div class="empty"><h2>${q ? "No datasets found" : "Catalog your first CSV"}</h2>
        ${q ? "<button data-clear>Clear search</button>" : '<p>Index column names, types and counts. Rows stay out of the catalog.</p><button class="primary" data-new>Add dataset</button>'}</div>`;
      }
    } else if (select) await openDataset(list.items[0].id, false);
  } catch (e) {
    if (token === searchId) {
      nav.textContent = e.message;
      $("#total").textContent = "–";
      if (select) {
        active = null;
        ++pageId;
        $("#detail").textContent = e.message;
      }
    }
  }
}
async function openDataset(id, focus = true, rev = null, nextTab = 0) {
  const token = ++viewId;
  try {
    const d = await api(`dataset?id=${id}` + (rev ? `&rev=${rev}` : ""));
    if (token !== viewId) return;
    active = d;
    tab = nextTab;
    field = 0;
    document
      .querySelectorAll("[data-open]")
      .forEach((b) => b.setAttribute("aria-current", +b.dataset.open === d.id));
    if (focus) {
      document.body.classList.add("viewing");
      window.scrollTo(0, 0);
    }
    const v = d.profile;
    $("#detail").innerHTML =
      `<div class="eyebrow"><button class="mobile" data-back>${icon("back")} Catalog</button>
      <span class="tag">${icon("db", 15)} ${esc(d.source)}</span><span> / </span>v${d.selected}${d.selected === d.rev ? " · Latest" : " <button data-latest>Latest</button>"}
      <div class="spacer"></div><button data-version>${icon("plus", 16)}Add version</button></div>
      <div class="hero">${art}<div class="intro"><h1>${esc(d.title)}</h1><p>${esc(d.description)}</p></div>
      <div class="meta"><span>${icon("rows")} <strong>${fmt(v.rows)}</strong> rows</span>
      <span>${icon("columns")} <strong>${v.columns.length}</strong> columns</span>
      ${digest("sha256", "SHA-256")}</div></div>
      <div class="tabs">${["Schema", "Similar columns", "Versions", "Lineage"].map((t, i) => `<button data-tab="${i}">${icon(["grid", "similarity", "history", "branch"][i], 16)}${t}${i === 2 ? `<span class="counter">${d.rev}</span>` : ""}</button>`).join("")}</div>
      <div class="panel"></div>`;
    $("#detail").scrollTop = 0;
    await render();
  } catch (e) {
    toast(e.message);
  }
}
function digest(key, title) {
  const hash = active.profile[key];
  return `<button class="digest" title="Copy ${title} · ${hash}" data-copy="${key}">${title} &nbsp;${hash.slice(0, 10)}… ${icon("copy", 14)}</button>`;
}
function schema() {
  const v = active.profile;
  return `<div class="sheet"><table><thead><tr><th>Column</th><th>Type</th><th class="num optional">Distinct</th><th class="num">Nulls</th><th class="num">Filled</th><th></th></tr></thead><tbody>
    ${v.columns
      .map((c, i) => {
        const pct = 100 * (1 - c.nulls / v.rows);
        const filled =
          pct > 99.95 && c.nulls > 0
            ? "&gt;99.9"
            : pct > 0 && pct < 0.05
              ? "&lt;0.1"
              : +pct.toFixed(1);
        return `<tr><td><code>${esc(c.name)}</code></td><td><span class="kind ${c.type}">${c.type}</span></td>
      <td class="num optional">${fmt(c.distinct)}</td><td class="num">${fmt(c.nulls)}</td><td class="num"><span class="quality"><meter max="100" value="${pct}"></meter>${filled}%</span></td>
      <td class="num"><button class="find" data-field="${i}" title="Find similar columns" aria-label="Find matches for ${esc(c.name)}">${icon("similarity", 16)}</button></td></tr>`;
      })
      .join("")}</tbody></table></div>
    <div class="below"><small>Inferred from all rows · Blank cells and NA count as null.</small>${digest("schema", "Schema")}</div>`;
}
function options(values, selected) {
  return values
    .map(
      ([i, text]) =>
        `<option value="${i}" ${i === selected ? "selected" : ""}>${esc(text)}</option>`,
    )
    .join("");
}
function versions() {
  const d = active;
  const revisions = Array.from({ length: d.rev }, (_, i) => [
    d.rev - i,
    "v" + (d.rev - i),
  ]);
  return `<div class="row"><h3>Version history</h3><div class="flex">Inspect <select aria-label="Inspect version" id="inspect">${options(revisions, d.selected)}</select></div></div>
    <p>CSV SHA-256</p><code>${d.profile.sha256}</code>
    <p>Schema SHA-256</p><code>${d.profile.schema}</code><hr>
    ${
      d.rev === 1
        ? "<p>Add a second version to compare changes.</p>"
        : `<div class="row"><h3>Compare versions</h3><div class="flex">
    <select id="older" aria-label="From version">${options(revisions, Math.max(1, d.selected - 1))}</select>${icon("arrow")}
    <select id="newer" aria-label="To version">${options(revisions, Math.max(2, d.selected))}</select></div></div><div id="diff"></div>`
    }`;
}
async function compare() {
  const token = ++pageId;
  const from = $("#older").value,
    to = $("#newer").value;
  const target = $("#diff");
  if (from === to) {
    target.textContent = "Choose two different versions.";
    return;
  }
  const d = await api(`diff?id=${active.id}&from=${from}&to=${to}`);
  if (token !== pageId) return;
  const rows = [
    ...d.added.map((k) => [k, "Added", "–", "Present"]),
    ...d.removed.map((k) => [k, "Removed", "Present", "–"]),
    ...d.changed.map((c) => [c.name, c.field, c.before, c.after]),
  ];
  target.innerHTML =
    `<p>${d.rows > 0 ? "+" : ""}${fmt(d.rows)} rows · ${d.added.length} added columns · ${d.removed.length} removed ${d.reordered ? " · Column order changed" : ""}</p>` +
    (rows.length
      ? `<div class="sheet"><table><thead><tr><th>Column</th><th>Change</th><th>v${from}</th><th>v${to}</th></tr></thead>
    <tbody>${rows.map((row) => "<tr>" + row.map((v) => "<td>" + esc(fmt(v)) + "</td>").join("") + "</tr>").join("")}</tbody></table></div>`
      : "No column statistics or type changes.");
}
function lineage() {
  const group = (list, up) =>
    list.length
      ? `<div class="sheet">${list
          .map(
            (n) => `<div class="node">
    <button data-go="${n.id}">${icon("grid")}${esc(n.title)}</button>
    <button data-unlink="${n.id}" data-up="${up}" class="icon" aria-label="Unlink ${esc(n.title)}" title="Unlink">${icon("close")}</button></div>`,
          )
          .join("")}</div>`
      : `<p>No ${up ? "upstream" : "downstream"} links.</p>`;
  return `<div class="row"><h3>Dataset lineage</h3><button data-parent>${icon("plus")}Link upstream</button></div>
    <p>Direct links apply across all versions. Follow a dataset to explore its sources.</p>
    ${group(active.parents, true)}<div class="connector">↓ Source for</div>
    <div class="current">${esc(active.title)}</div><div class="connector">↓ Source for</div>${group(active.children, false)}`;
}
async function render() {
  const token = ++pageId;
  document
    .querySelectorAll("[data-tab]")
    .forEach((b) => b.setAttribute("aria-pressed", +b.dataset.tab === tab));
  const el = $(".panel");
  if (tab === 0) el.innerHTML = schema();
  if (tab === 1) {
    el.innerHTML = `<div class="row"><h3>Match a column</h3><select id="field" aria-label="Column to match">${options(
      active.profile.columns.map((c, i) => [i, c.name]),
      field,
    )}</select></div>
      <p>Scores out of 100 use shared concepts, inferred types, units, filled and distinct ratios. Verify suggested matches before use.</p><div id="matches">Looking for matches…</div>`;
    const matches = await api(
      `similar?id=${active.id}&rev=${active.selected}&column=${field}`,
    );
    if (token !== pageId) return;
    $("#matches").innerHTML = matches.length
      ? `<div class="sheet">${matches
          .map(
            (
              m,
            ) => `<button class="match" data-go="${m.id}"><span class="rank">${m.score}</span><span>
      ${esc(m.title)} <code>${esc(m.name)}</code><small>${m.type} · ${esc(m.concepts.join(", "))}${m.compatible ? "" : " · Check type"}${m.unit_warning ? " · Check units" : ""}</small></span>
      <span class="spacer"></span>${icon("arrow")}</button>`,
          )
          .join("")}</div>`
      : "No close matches in other datasets.";
  }
  if (tab === 2) {
    el.innerHTML = versions();
    if ($("#diff")) await compare();
  }
  if (tab === 3) el.innerHTML = lineage();
}
function dialog(title, body) {
  modal.innerHTML = `<div class="row"><h2 id="dialogTitle">${esc(title)}</h2><button class="icon" data-close aria-label="Close">${icon("close")}</button></div>
    ${body}<div class="error" role="alert"></div>`;
  modal.showModal();
}
function upload(mode) {
  const transfer = mode === "import",
    version = mode === "version";
  const title = transfer
    ? "Transfer catalog"
    : version
      ? "Add version"
      : "Add dataset";
  const info = transfer
    ? `<p>Export all metadata, versions and lineage as JSON. Source rows are excluded.</p>
    <a class="button" href="/api/export" download>${icon("download")} Export catalog</a><hr>
    <h3>Import catalog</h3><p>Use a trusted Shoal export up to 32 MiB. If any title conflicts, nothing is imported.</p>`
    : `<p>${version ? `Append to <b>${esc(active.title)}</b>. ` : ""}Choose a UTF-8 CSV with a header, up to 4 MiB. Only metadata is saved.</p>`;
  dialog(
    title,
    `${info}<form id="upload"><label>${transfer ? "Catalog JSON" : "CSV file"}<input type="file" id="file" accept="${transfer ? ".json" : ".csv"}" required></label>
    ${
      mode === "new"
        ? `<label>Dataset title<input id="title" maxlength="100" required></label>
      <label>Description (optional)<input id="description" maxlength="320"></label>
      <label>Source<input id="source" maxlength="80" value="Local CSV" required></label>`
        : ""
    }
    <button class="primary" type="submit">${transfer ? "Import catalog" : title}</button></form>`,
  );
  const target = active;
  $("#file").onchange = () => {
    if ($("#title") && !$("#title").value)
      $("#title").value =
        $("#file")
          .files[0]?.name.replace(/\.csv$/i, "")
          .slice(0, 100) || "";
  };
  $("#upload").onsubmit = async (e) => {
    e.preventDefault();
    const btn = e.target.querySelector("button");
    const error = modal.querySelector(".error");
    error.textContent = "";
    btn.disabled = true;
    try {
      const file = $("#file").files[0];
      if (file.size > (transfer ? 32 : 4) * 1024 ** 2)
        throw Error("File exceeds the size limit.");
      const data = new TextDecoder("utf-8", {
        fatal: true,
        ignoreBOM: true,
      }).decode(await file.arrayBuffer());
      if (!modal.open || !btn.isConnected) return;
      let result;
      if (transfer) {
        // Preserve duplicate keys for server-side validation.
        const res = await fetch("/api/import", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: data,
        });
        result = await res.json();
        if (!res.ok) throw Error(result.error || "Import failed.");
      } else
        result = await api("add", {
          csv: data,
          ...(version
            ? { dataset: target.id, base: target.rev }
            : {
                title: $("#title").value,
                description: $("#description").value,
                source: $("#source").value,
              }),
        });
      modal.close();
      $("#search").value = "";
      await search(0, transfer);
      if (!transfer) await openDataset(result.id, true, null, version ? 2 : 0);
      toast(
        transfer
          ? `Imported ${result.imported} datasets.`
          : version
            ? "Version added."
            : "Dataset indexed.",
      );
    } catch (err) {
      error.textContent =
        err instanceof SyntaxError ? "Invalid JSON file." : err.message;
    } finally {
      btn.disabled = false;
    }
  };
}
function chooseParent() {
  dialog(
    "Link upstream",
    `<p>Select a source for ${esc(active.title)}.</p><input id="lookup" placeholder="Search sources" aria-label="Search sources"><nav id="choices"></nav>`,
  );
  let lookupId = 0;
  async function lookup(offset = 0) {
    const token = ++lookupId;
    const list = await api(
      "search?q=" +
        encodeURIComponent($("#lookup").value) +
        "&offset=" +
        offset,
    );
    if (token !== lookupId || !$("#choices")) return;
    const filtered = list.items.filter(
      (d) => d.id !== active.id && !active.parents.some((p) => p.id === d.id),
    );
    if (!offset) $("#choices").innerHTML = "";
    $("#next")?.remove();
    const next = offset + list.items.length;
    $("#choices").insertAdjacentHTML(
      "beforeend",
      items(filtered, "source") +
        (next < list.total ? `<button id="next">More</button>` : ""),
    );
    if (!$("#choices").children.length)
      $("#choices").textContent = "No available datasets.";
    if ($("#next")) $("#next").onclick = () => lookup(next).catch(fail);
  }
  $("#lookup").oninput = () => lookup().catch(fail);
  lookup().catch(fail);
}
function fail(e) {
  if (modal.open) modal.querySelector(".error").textContent = e.message;
  else toast(e.message);
}
async function action(b) {
  const a = b.dataset;
  if ("close" in a) modal.close();
  if ("back" in a) {
    document.body.classList.remove("viewing");
    window.scrollTo(0, 0);
  }
  if ("new" in a || b.id === "add") upload("new");
  if ("version" in a) upload("version");
  if (b.id === "transfer") upload("import");
  if (b.id === "refresh" || "clear" in a) {
    $("#search").value = "";
    await search();
  }
  if ("more" in a) await search(+a.more, false);
  if ("open" in a) await openDataset(+a.open);
  if ("latest" in a) await openDataset(active.id);
  if ("go" in a) {
    $("#search").value = "";
    await search(0, false);
    await openDataset(+a.go);
  }
  if ("tab" in a) {
    tab = +a.tab;
    await render();
  }
  if ("field" in a) {
    field = +a.field;
    tab = 1;
    await render();
  }
  if ("copy" in a) {
    const hash = active.profile[a.copy];
    try {
      await navigator.clipboard.writeText(hash);
      toast("SHA-256 copied.");
    } catch {
      dialog("Copy SHA-256", `<p><code>${hash}</code></p>`);
    }
  }
  if ("parent" in a) chooseParent();
  if ("unlink" in a && !confirm("Remove this lineage link?")) return;
  if ("source" in a || "unlink" in a) {
    const other = +(a.source || a.unlink);
    const [parent, child] =
      a.up === "false" ? [active.id, other] : [other, active.id];
    await api("link", { parent, child, remove: "unlink" in a });
    modal.close();
    await openDataset(active.id, true, active.selected, 3);
  }
}
document.onclick = (e) => {
  const b = e.target.closest("button");
  if (b) action(b).catch(fail);
};
document.onchange = (e) => {
  if (e.target.id === "field") {
    field = +e.target.value;
    render().catch(fail);
  }
  if (e.target.id === "inspect")
    openDataset(active.id, true, +e.target.value, 2);
  if (["older", "newer"].includes(e.target.id)) compare().catch(fail);
};
document.onkeydown = (e) => {
  if (e.key === "/" && !modal.open && !e.target.matches("input,select")) {
    e.preventDefault();
    document.body.classList.remove("viewing");
    $("#search").focus();
  }
};
$("#search").oninput = () => search();
$(".search").insertAdjacentHTML("afterbegin", icon("search"));
$("#refresh").innerHTML = icon("refresh", 16);
$("#add").insertAdjacentHTML("afterbegin", icon("plus"));
$("#transfer").insertAdjacentHTML("afterbegin", icon("transfer"));
search();
