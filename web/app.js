"use strict";

const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtH = m => { const h = m / 60; return h >= 10 ? `${Math.round(h).toLocaleString()} h` : `${h.toFixed(1)} h`; };
const PAGE = 120;

let DATA = { games: [], notes: {}, statuses: {}, stats: null };
let shown = PAGE;

async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, opt);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || `HTTP ${r.status}`);
  return j;
}

function banner(msg) {
  const b = $("#banner");
  b.hidden = !msg;
  b.innerHTML = msg || "";
}

// ---------------------------------------------------------------- tabs
function showTab(name) {
  document.querySelectorAll(".tabs button").forEach(b => b.setAttribute("aria-selected", String(b.dataset.tab === name)));
  document.querySelectorAll(".tab").forEach(s => (s.hidden = s.id !== `tab-${name}`));
  try { localStorage.setItem("tab", name); } catch {}
  if (name === "profile") loadProfile();
  if (name === "settings") loadSettings();
}
document.querySelectorAll(".tabs button").forEach(b => b.addEventListener("click", () => showTab(b.dataset.tab)));

// ---------------------------------------------------------------- load / sync
async function load() {
  DATA = await api("/api/library");
  $("#synced").textContent = DATA.synced_at ? `Synced ${new Date(DATA.synced_at).toLocaleString()}` : "Not synced yet";
  if (!DATA.games.length) {
    banner("No library yet. Press <b>Sync</b> to read your games from GOG Galaxy 2.0.");
  } else if (!DATA.has_profile) {
    banner('Tip: write a short <a href="#" data-go="profile">taste profile</a> so Claude knows why you like what you play.');
  } else banner("");
  fillFilters();
  renderLibrary();
  renderStats();
}

$("#syncBtn").addEventListener("click", () => runSync());

async function runSync() {
  const b = $("#syncBtn");
  if (b.disabled) return;
  b.disabled = true; b.textContent = "Syncing…";
  try {
    const { report } = await api("/api/sync", {});
    await load();
    if (report?.length) banner(`Synced. ${report.map(esc).join(" · ")}`);
    return true;
  }
  catch (e) { banner(esc(e.message)); return false; }
  finally { b.disabled = false; b.textContent = "Sync"; }
}

document.addEventListener("click", e => {
  const go = e.target.closest("[data-go]");
  if (go) { e.preventDefault(); showTab(go.dataset.go); }
});

// ---------------------------------------------------------------- library
function fillFilters() {
  const plats = new Map(), tags = new Map();
  for (const g of DATA.games) {
    g.platforms.forEach(p => plats.set(p, (plats.get(p) || 0) + 1));
    [...g.genres, ...g.themes].forEach(t => tags.set(t, (tags.get(t) || 0) + 1));
  }
  const opts = (sel, map, first) => {
    const cur = sel.value;
    sel.innerHTML = `<option value="">${first}</option>` +
      [...map].sort((a, b) => b[1] - a[1]).map(([k, n]) => `<option value="${esc(k)}">${esc(k)} (${n})</option>`).join("");
    sel.value = cur;
  };
  opts($("#fPlatform"), plats, "All platforms");
  opts($("#fGenre"), tags, "All genres &amp; themes");
  const st = $("#fState");
  if (!st.querySelector("[data-status]")) {
    for (const [k, v] of Object.entries(DATA.statuses)) st.insertAdjacentHTML("beforeend", `<option data-status value="s:${k}">${esc(v)}</option>`);
  }
}

// Your own tags: click to narrow the library down. Several tags must all match.
const LEAD_TAGS = ["solo", "coop", "pvp", "short", "medium", "long", "endless"];
const activeTags = new Set();
const TAGS_SHOWN = 26;
let allTags = false;

function renderTagBar(list) {
  const all = new Map(), here = new Map();
  for (const g of DATA.games) if (!g.hidden || $("#fHidden").checked) g.tags.forEach(t => all.set(t, (all.get(t) || 0) + 1));
  for (const g of list) g.tags.forEach(t => here.set(t, (here.get(t) || 0) + 1));
  for (const t of [...activeTags]) if (!all.has(t)) activeTags.delete(t);
  const lead = t => { const i = LEAD_TAGS.indexOf(t); return i < 0 ? LEAD_TAGS.length : i; };
  const tags = [...all.keys()].sort((a, b) => lead(a) - lead(b) || all.get(b) - all.get(a) || a.localeCompare(b));
  const bar = $("#tagBar");
  bar.hidden = !tags.length;
  const shownTags = allTags ? tags : tags.filter((t, i) => i < TAGS_SHOWN || activeTags.has(t));
  bar.innerHTML = shownTags.map(t => {
    const n = here.get(t) || 0, on = activeTags.has(t);
    return `<button type="button" class="tag" data-tag="${esc(t)}" aria-pressed="${on}" ${n || on ? "" : "disabled"}>${esc(t)} <span>${n}</span></button>`;
  }).join("")
    + (tags.length > TAGS_SHOWN ? `<button type="button" class="tag clear" data-more>${allTags ? "Fewer tags" : `All ${tags.length} tags`}</button>` : "")
    + (activeTags.size ? `<button type="button" class="tag clear" data-clear>Clear tags</button>` : "");
}
$("#tagBar").addEventListener("click", e => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.more !== undefined) { allTags = !allTags; return renderLibrary(false); }
  if (b.dataset.clear !== undefined) activeTags.clear();
  else if (!activeTags.delete(b.dataset.tag)) activeTags.add(b.dataset.tag);
  renderLibrary();
});

function filtered() {
  const q = $("#q").value.trim().toLowerCase();
  const plat = $("#fPlatform").value, state = $("#fState").value, tag = $("#fGenre").value;
  const min = +$("#fScore").value, hidden = $("#fHidden").checked, sort = $("#fSort").value;
  const notes = DATA.notes, mine = [...activeTags];
  let list = DATA.games.filter(g =>
    (hidden || !g.hidden) &&
    (!q || g.title.toLowerCase().includes(q)) &&
    mine.every(t => g.tags.includes(t)) &&
    (!plat || g.platforms.includes(plat)) &&
    (!tag || g.genres.includes(tag) || g.themes.includes(tag)) &&
    (g.score || 0) >= min &&
    (!state ||
      (state === "played" && (g.minutes || g.last_played)) ||
      (state === "untouched" && !g.minutes && !g.last_played && !notes[g.id]) ||
      (state === "noted" && notes[g.id]) ||
      (state.startsWith("s:") && notes[g.id]?.status === state.slice(2))));
  const by = {
    hours: (a, b) => b.minutes - a.minutes || (b.score || 0) - (a.score || 0),
    recent: (a, b) => (b.last_played || "").localeCompare(a.last_played || ""),
    score: (a, b) => (b.score || 0) - (a.score || 0),
    added: (a, b) => (b.added || "").localeCompare(a.added || ""),
    year: (a, b) => (b.year || 0) - (a.year || 0),
    title: (a, b) => a.title.localeCompare(b.title),
  }[sort];
  return list.sort((a, b) => by(a, b) || a.title.localeCompare(b.title));
}

function card(g) {
  const n = DATA.notes[g.id];
  const cover = g.cover
    ? `<img class="cover" loading="lazy" alt="${esc(g.title)}" src="${esc(g.cover)}" onerror="this.replaceWith(Object.assign(document.createElement('div'),{className:'cover none',textContent:this.alt}))">`
    : `<div class="cover none">${esc(g.title)}</div>`;
  const line = [g.minutes ? fmtH(g.minutes) : null, g.score ? `★ ${g.score}` : null, g.platforms.join(", ")].filter(Boolean).join(" · ");
  return `<button class="game" data-id="${esc(g.id)}">${cover}<span class="meta">
    <span class="t">${esc(g.title)}</span><span class="s">${esc(line)}</span>
    ${g.tags.length ? `<span class="s tg" title="${esc(g.tags.join(", "))}">${esc(g.tags.join(" · "))}</span>` : ""}
    ${n?.status ? `<span><span class="pill status">${esc(DATA.statuses[n.status])}</span></span>` : ""}</span></button>`;
}

function renderLibrary(reset = true) {
  if (reset) shown = PAGE;
  const list = filtered();
  renderTagBar(list);
  $("#count").textContent = `${list.length.toLocaleString()} games`;
  $("#grid").innerHTML = list.slice(0, shown).map(card).join("");
  $("#moreBtn").hidden = list.length <= shown;
}
["#q", "#fPlatform", "#fState", "#fGenre", "#fScore", "#fSort", "#fHidden"].forEach(s =>
  $(s).addEventListener(s === "#q" ? "input" : "change", () => renderLibrary()));
$("#moreBtn").addEventListener("click", () => { shown += PAGE * 2; renderLibrary(false); });
$("#grid").addEventListener("click", e => { const c = e.target.closest(".game"); if (c) openGame(c.dataset.id); });

// ---------------------------------------------------------------- detail + note
function openGame(id) {
  const g = DATA.games.find(x => x.id === id);
  if (!g) return;
  const n = DATA.notes[id] || {};
  const per = Object.entries(g.minutes_by_platform).map(([p, m]) => `${p} ${fmtH(m)}`).join(", ");
  const facts = [
    ["Platforms", g.platforms.join(", ")],
    ["Playtime", g.minutes ? `${fmtH(g.minutes)}${Object.keys(g.minutes_by_platform).length > 1 ? ` (${per})` : ""}` : "none recorded"],
    ["Last played", g.last_played || "—"],
    ["In library since", g.added || "—"],
    ["Critics score", g.score ?? "—"],
    ["Released", g.year ?? "—"],
    ["Genres", g.genres.join(", ") || "—"],
    ["Themes", g.themes.join(", ") || "—"],
    ["Developer", g.developers.join(", ") || "—"],
    ...(g.achievements ? [["Achievements", `${g.achievements[0]} / ${g.achievements[1]}`]] : []),
  ];
  const opts = `<option value="">No status</option>` + Object.entries(DATA.statuses)
    .map(([k, v]) => `<option value="${k}" ${n.status === k ? "selected" : ""}>${esc(v)}</option>`).join("");
  $("#detailBody").innerHTML = `<div class="detail">
    <div>${g.cover ? `<img alt="" src="${esc(g.cover)}">` : ""}</div>
    <div><h2>${esc(g.title)}</h2>
      <dl class="facts">${facts.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
      <p class="summary">${esc(g.summary)}</p>
      <form class="note" id="noteForm">
        <b>Your note</b>
        <div class="row"><select name="status" aria-label="Status">${opts}</select>
          <label>Real hours <input name="hours" type="number" min="0" step="0.5" style="width:90px" value="${n.hours ?? ""}"></label></div>
        <textarea name="verdict" rows="3" placeholder="What did you like, what put you off? The reasons matter most.">${esc(n.verdict || "")}</textarea>
        <label class="tagsfield">Your tags <input name="tags" value="${esc(g.tags.join(", "))}" placeholder="solo, automation, short" autocomplete="off"></label>
        <div class="row"><button class="btn primary">Save</button>
          <button type="button" class="btn" id="askAbout">Ask Claude about this game</button>
          <span class="muted" id="noteStatus" role="status"></span></div>
      </form></div></div>`;
  $("#noteForm").addEventListener("submit", async e => {
    e.preventDefault();
    const f = new FormData(e.target);
    try {
      const { note } = await api("/api/note", { id, status: f.get("status"), verdict: f.get("verdict"), hours: f.get("hours") });
      if (note) DATA.notes[id] = note; else delete DATA.notes[id];
      const typed = f.get("tags").split(",").map(t => t.trim()).filter(Boolean);
      if (typed.join() !== g.tags.join()) {
        g.tags = (await api("/api/tags", { id, tags: typed })).tags;
        e.target.elements.tags.value = g.tags.join(", ");
      }
      $("#noteStatus").textContent = "Saved.";
      renderLibrary(false);
    } catch (err) { $("#noteStatus").textContent = err.message; }
  });
  $("#askAbout").addEventListener("click", () => {
    $("#detail").close();
    $("#question").value = `Would "${g.title}" suit me right now? What should I expect, and is there something in my library that fits better?`;
    showTab("ask");
  });
  $("#detail").showModal();
}

// ---------------------------------------------------------------- stats
const tip = $("#tip");
document.addEventListener("pointermove", e => {
  const t = e.target.closest("[data-tip]");
  if (!t) { tip.hidden = true; return; }
  tip.textContent = t.dataset.tip;
  tip.hidden = false;
  const x = Math.min(e.clientX + 12, innerWidth - tip.offsetWidth - 8);
  tip.style.left = `${x}px`; tip.style.top = `${e.clientY + 14}px`;
});

function bars(el, rows, unit) {
  const max = Math.max(1, ...rows.map(r => r.value));
  el.innerHTML = rows.map(r => {
    const v = `${Math.round(r.value).toLocaleString()} ${unit}`;
    return `<span class="lbl" title="${esc(r.label)}">${esc(r.label)}</span>
      <span class="track" data-tip="${esc(r.label)}: ${v}"><span class="fill" style="width:${(r.value / max) * 82}%"></span><span class="val">${v}</span></span>`;
  }).join("");
}

function renderStats() {
  const s = DATA.stats;
  if (!s) { $("#kpis").innerHTML = ""; return; }
  const k = [
    [s.games.toLocaleString(), "games"],
    [`${Math.round(s.hours).toLocaleString()} h`, "recorded playtime"],
    [s.played.toLocaleString(), "games with playtime"],
    [s.untouched.toLocaleString(), "untouched"],
    [s.gems.toLocaleString(), "untouched, score 85+"],
    [`${s.top10_share} %`, "of all time in the top 10"],
  ];
  $("#kpis").innerHTML = k.map(([v, l]) => `<div class="kpi"><b>${v}</b><span>${l}</span></div>`).join("");
  bars($("#cGenre"), s.genre_hours, "h");
  bars($("#cTheme"), s.theme_hours, "h");
  bars($("#cPlatHours"), s.platform_hours, "h");
  bars($("#cPlatGames"), s.platform_games, "games");

  bars($("#cBacklog"), s.backlog_genres, "games");
  $("#figTagHours").hidden = !s.tag_hours.length;
  $("#figTagBacklog").hidden = !s.backlog_tags.length;
  bars($("#cTagHours"), s.tag_hours, "h");
  bars($("#cTagBacklog"), s.backlog_tags, "games");

  const rank = (el, rows, fn) => { el.innerHTML = rows.map(r => `<li data-id="${esc(r.id)}"><span class="rt">${esc(r.title)}</span> <span class="rv">${fn(r)}</span></li>`).join("") || "<li class='muted'>Nothing yet</li>"; };
  rank($("#lTop"), s.top, r => `${Math.round(r.hours).toLocaleString()} h`);
  rank($("#lRecent"), s.recent, r => r.last_played);
  rank($("#lGems"), s.gem_list, r => `★ ${r.score} · ${r.genres.slice(0, 2).join(", ")}`);
}
document.querySelectorAll(".rank").forEach(el => el.addEventListener("click", e => { const li = e.target.closest("li[data-id]"); if (li) openGame(li.dataset.id); }));

// ---------------------------------------------------------------- ask claude
const PRESETS = [
  ["Tonight", "What should I play tonight? One evening, 2–4 hours, solo. Three options from my library."],
  ["Hidden gems", "Which highly rated games in my library have I never touched that fit my taste? Five picks, best first."],
  ["Finish something", "Which games I started and dropped are worth going back to, and which should I let go?"],
  ["Something different", "Suggest one game from my library that is a bit outside my comfort zone but connects to what I love."],
  ["Co-op with friends", "Which multiplayer or co-op games in my library would suit a relaxed evening with friends?"],
  ["My taste", "Based on my library and notes, describe my taste as a gamer. What patterns do you see, and what am I missing?"],
];
$("#presets").innerHTML = PRESETS.map(([l, q]) => `<button type="button" data-q="${esc(q)}">${esc(l)}</button>`).join("");
$("#presets").addEventListener("click", e => { const b = e.target.closest("button"); if (b) $("#question").value = b.dataset.q; });

async function buildPrompt() {
  const scope = document.querySelector("input[name=scope]:checked").value;
  const { text } = await api("/api/context", { question: $("#question").value, scope });
  return text;
}

async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; }
  catch {
    const ta = Object.assign(document.createElement("textarea"), { value: text });
    document.body.append(ta); ta.select();
    const ok = document.execCommand("copy"); ta.remove(); return ok;
  }
}

$("#copyOpen").addEventListener("click", async () => {
  const s = $("#askStatus");
  const win = window.open("about:blank", "_blank"); // open now, so the popup isn't blocked
  try {
    const text = await buildPrompt();
    const ok = await copyText(text);
    s.textContent = ok ? `Copied ${Math.round(text.length / 4).toLocaleString()} tokens. Paste it into the new chat.` : "Copy failed: use Download instead.";
    if (win) win.location.href = "https://claude.ai/new"; else window.open("https://claude.ai/new", "_blank");
  } catch (e) { s.textContent = e.message; win?.close(); }
});

$("#download").addEventListener("click", async () => {
  try {
    const text = await buildPrompt();
    const a = Object.assign(document.createElement("a"), {
      href: URL.createObjectURL(new Blob([text], { type: "text/markdown" })), download: "game-library-prompt.md" });
    a.click(); URL.revokeObjectURL(a.href);
    $("#askStatus").textContent = "Downloaded. Attach the file in a new claude.ai chat.";
  } catch (e) { $("#askStatus").textContent = e.message; }
});

$("#preview").addEventListener("click", async () => {
  const p = $("#promptPreview");
  if (!p.hidden) { p.hidden = true; return; }
  try { const t = await buildPrompt(); p.textContent = t; p.hidden = false; $("#askStatus").textContent = `${t.length.toLocaleString()} characters, about ${Math.round(t.length / 4).toLocaleString()} tokens`; }
  catch (e) { $("#askStatus").textContent = e.message; }
});

// ---------------------------------------------------------------- profile
async function loadProfile() {
  const { text, exists } = await api("/api/profile");
  if (document.activeElement !== $("#profile")) $("#profile").value = text;
  $("#profileTemplate").hidden = exists;
}
$("#saveProfile").addEventListener("click", async () => {
  try {
    await api("/api/profile", { text: $("#profile").value });
    $("#profileStatus").textContent = "Saved.";
    $("#profileTemplate").hidden = true;
    DATA.has_profile = true;
  } catch (e) { $("#profileStatus").textContent = e.message; }
});

// ---------------------------------------------------------------- settings
function renderSettings({ settings, default_db, data_dir, galaxy, steam }) {
  $("#dataDir").textContent = data_dir;
  const f = $("#settingsForm").elements;
  f.galaxy_db.value = settings.galaxy_db;
  f.galaxy_db.placeholder = default_db;
  f.steam_dir.value = settings.steam_dir;
  for (const k of ["steam_playtime", "steam_add_missing", "hide_test_builds"]) f[k].checked = settings[k];
  f.steam_add_missing.disabled = !settings.steam_playtime;

  $("#galaxyStatus").textContent = galaxy.found ? `Found: ${galaxy.path}` : galaxy.error;
  const skip = new Set(settings.skip_platforms);
  const rows = [...galaxy.platforms];
  for (const name of skip) if (!rows.some(r => r.name === name)) rows.push({ name, releases: 0, newest: null, connection: null });
  $("#platformRows").innerHTML = rows.map(r => `<tr>
    <td><input type="checkbox" name="platform" value="${esc(r.name)}" aria-label="Read ${esc(r.name)}" ${skip.has(r.name) ? "" : "checked"}></td>
    <td>${esc(r.name)}</td><td class="num">${r.releases.toLocaleString()}</td>
    <td>${esc(r.newest || "—")}</td><td>${esc((r.connection || "—").toLowerCase())}</td></tr>`).join("")
    || `<tr><td colspan="5" class="muted">No platforms found.</td></tr>`;

  $("#steamStatus").textContent = steam.found
    ? `Found: ${steam.dir}. Playtime last written ${steam.updated}.`
    : steam.dir ? `Found ${steam.dir}, but no account has played on this PC.` : "Steam was not found on this PC.";
}

async function loadSettings() {
  try { renderSettings(await api("/api/settings")); }
  catch (e) { $("#settingsStatus").textContent = e.message; }
}
$("#settingsForm").elements.steam_playtime.addEventListener("change", e => {
  $("#settingsForm").elements.steam_add_missing.disabled = !e.target.checked;
});
$("#settingsForm").addEventListener("submit", async e => {
  e.preventDefault();
  const f = e.target.elements, s = $("#settingsStatus");
  const body = {
    galaxy_db: f.galaxy_db.value, steam_dir: f.steam_dir.value,
    steam_playtime: f.steam_playtime.checked, steam_add_missing: f.steam_add_missing.checked,
    hide_test_builds: f.hide_test_builds.checked,
    skip_platforms: [...e.target.querySelectorAll("input[name=platform]:not(:checked)")].map(i => i.value),
  };
  try {
    renderSettings(await api("/api/settings", body));
    s.textContent = "Saved.";
    if (e.submitter?.value === "sync") {
      s.textContent = "Saved. Syncing…";
      s.textContent = await runSync() ? "Saved and synced." : "Saved, but the sync failed (see the message at the top).";
      loadSettings();
    }
  } catch (err) { s.textContent = err.message; }
});

// ---------------------------------------------------------------- start
const TABS = ["library", "stats", "ask", "profile", "settings"];
let start = location.hash.slice(1);
if (!TABS.includes(start)) { try { start = localStorage.getItem("tab"); } catch {} }
showTab(TABS.includes(start) ? start : "library");
load().catch(e => banner(`Could not load: ${esc(e.message)}`));
