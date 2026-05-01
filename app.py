from __future__ import annotations

import argparse
import contextlib
import csv
import io
import json
import mimetypes
import sqlite3
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socket import AF_INET, SOCK_STREAM, socket
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
DATA_DIR = ROOT_DIR / "data"
OUTPUT_DIR = ROOT_DIR / "output"
DB_PATH = OUTPUT_DIR / "airbnb_etl.db"
SUMMARY_CSV_PATH = OUTPUT_DIR / "airbnb_summary_by_city.csv"
REPORT_PATH = OUTPUT_DIR / "etl_report.md"

LISTING_COLUMNS = [
    "city",
    "name",
    "neighbourhood",
    "room_type",
    "price",
    "minimum_nights",
    "number_of_reviews",
    "availability_365",
    "reviews_per_month",
    "price_was_imputed",
    "price_source",
    "latitude",
    "longitude",
]

DOWNLOADS = {
    "database": (DB_PATH, "application/x-sqlite3"),
    "summary": (SUMMARY_CSV_PATH, "text/csv"),
    "report": (REPORT_PATH, "text/markdown"),
}


APP_HTML = r"""<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>SmartETL Airbnb</title>
  <style>
    :root {
      --bg: #f5f7fb;
      --surface: #ffffff;
      --muted-surface: #f8fafc;
      --border: #d8dee9;
      --text: #172033;
      --muted: #657083;
      --teal: #0f766e;
      --blue: #2563eb;
      --amber: #b45309;
      --red: #b91c1c;
      --green-soft: #ecfdf5;
      --amber-soft: #fffbeb;
      --shadow: 0 12px 30px rgba(15, 23, 42, .06);
    }

    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font: 14px/1.45 Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }
    button, input, select { font: inherit; }
    .layout {
      min-height: 100vh;
      display: grid;
      grid-template-columns: 292px minmax(0, 1fr);
    }
    aside {
      background: var(--surface);
      border-right: 1px solid var(--border);
      padding: 20px 18px;
      position: sticky;
      top: 0;
      height: 100vh;
      overflow: auto;
    }
    main {
      padding: 24px;
      max-width: 1340px;
      width: 100%;
      margin: 0 auto;
    }
    h1, h2, h3, p { margin-top: 0; }
    h1 {
      font-size: 32px;
      line-height: 1.12;
      margin-bottom: 8px;
      letter-spacing: 0;
    }
    h2 {
      font-size: 19px;
      margin-bottom: 14px;
      letter-spacing: 0;
    }
    h3 {
      font-size: 15px;
      margin-bottom: 10px;
      letter-spacing: 0;
    }
    .muted { color: var(--muted); }
    .brand {
      padding-bottom: 18px;
      border-bottom: 1px solid var(--border);
      margin-bottom: 18px;
    }
    .brand strong {
      display: block;
      font-size: 20px;
      margin-bottom: 4px;
    }
    .status {
      border-radius: 8px;
      padding: 10px 11px;
      border: 1px solid var(--border);
      background: var(--muted-surface);
      margin-bottom: 14px;
    }
    .status.ok {
      border-color: #a7f3d0;
      background: var(--green-soft);
      color: #064e3b;
    }
    .status.warn {
      border-color: #fde68a;
      background: var(--amber-soft);
      color: #78350f;
    }
    .status.error {
      border-color: #fecaca;
      background: #fef2f2;
      color: var(--red);
    }
    .btn {
      appearance: none;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      border-radius: 8px;
      padding: 10px 12px;
      cursor: pointer;
      min-height: 40px;
    }
    .btn:hover { border-color: #9aa7bb; }
    .btn.primary {
      background: var(--teal);
      border-color: var(--teal);
      color: white;
      width: 100%;
      font-weight: 650;
    }
    .btn:disabled {
      opacity: .58;
      cursor: wait;
    }
    .filter-group {
      margin-top: 18px;
      padding-top: 16px;
      border-top: 1px solid var(--border);
    }
    .filter-title {
      display: flex;
      justify-content: space-between;
      align-items: center;
      color: var(--muted);
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0;
      margin-bottom: 8px;
    }
    .option-stack {
      display: grid;
      gap: 6px;
    }
    .option {
      display: flex;
      align-items: center;
      gap: 8px;
      color: #283348;
      min-height: 28px;
    }
    input[type="checkbox"] {
      width: 16px;
      height: 16px;
      accent-color: var(--teal);
    }
    .field {
      width: 100%;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 9px 10px;
      background: #fff;
      color: var(--text);
      min-height: 38px;
    }
    .range-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
    }
    .hero {
      border-bottom: 1px solid var(--border);
      margin-bottom: 18px;
      padding-bottom: 18px;
      display: flex;
      justify-content: space-between;
      gap: 18px;
      align-items: flex-end;
    }
    .hero p {
      margin-bottom: 0;
      max-width: 720px;
    }
    .kpis {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
      margin-bottom: 18px;
    }
    .kpi {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 14px;
      box-shadow: var(--shadow);
      min-height: 102px;
    }
    .kpi-label {
      color: var(--muted);
      text-transform: uppercase;
      font-size: 12px;
      letter-spacing: 0;
      margin-bottom: 6px;
    }
    .kpi-value {
      font-size: 27px;
      line-height: 1.1;
      font-weight: 760;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .kpi-note {
      color: var(--muted);
      font-size: 13px;
      margin-top: 6px;
    }
    .tabs {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 14px;
    }
    .tab {
      border: 1px solid var(--border);
      background: var(--surface);
      border-radius: 8px;
      padding: 9px 13px;
      cursor: pointer;
      color: #283348;
    }
    .tab.active {
      border-color: var(--teal);
      color: var(--teal);
      background: #ecfdf5;
      font-weight: 680;
    }
    .panel {
      display: none;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 18px;
      box-shadow: var(--shadow);
    }
    .panel.active { display: block; }
    .grid-2 {
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
      gap: 16px;
    }
    .section {
      border-top: 1px solid var(--border);
      padding-top: 16px;
      margin-top: 16px;
    }
    .chart {
      display: grid;
      gap: 10px;
      min-height: 180px;
    }
    .bar-row {
      display: grid;
      grid-template-columns: 130px minmax(0, 1fr) 82px;
      gap: 10px;
      align-items: center;
    }
    .bar-track {
      background: #edf2f7;
      height: 14px;
      border-radius: 999px;
      overflow: hidden;
    }
    .bar-fill {
      background: var(--teal);
      height: 100%;
      min-width: 2px;
    }
    .stack {
      display: flex;
      height: 18px;
      border-radius: 999px;
      overflow: hidden;
      background: #edf2f7;
    }
    .stack span { height: 100%; }
    .legend {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      color: var(--muted);
      font-size: 12px;
      margin: 8px 0 14px;
    }
    .legend i {
      display: inline-block;
      width: 10px;
      height: 10px;
      border-radius: 2px;
      margin-right: 5px;
    }
    .table-wrap {
      width: 100%;
      overflow: auto;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: #fff;
    }
    table {
      width: 100%;
      border-collapse: collapse;
      min-width: 760px;
    }
    th, td {
      text-align: left;
      padding: 10px 11px;
      border-bottom: 1px solid #edf2f7;
      vertical-align: top;
    }
    th {
      position: sticky;
      top: 0;
      background: var(--muted-surface);
      color: #334155;
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0;
      z-index: 1;
    }
    tr:last-child td { border-bottom: 0; }
    .toolbar {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 12px;
    }
    .scatter {
      width: 100%;
      height: 300px;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: #f8fafc;
      overflow: hidden;
    }
    .artifact-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 12px;
      margin-bottom: 16px;
    }
    .artifact {
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 13px;
      background: #fff;
    }
    .artifact a {
      color: var(--teal);
      text-decoration: none;
      font-weight: 650;
    }
    pre {
      white-space: pre-wrap;
      word-break: break-word;
      background: #111827;
      color: #e5e7eb;
      border-radius: 8px;
      padding: 14px;
      max-height: 520px;
      overflow: auto;
    }
    .empty {
      border: 1px dashed var(--border);
      border-radius: 8px;
      padding: 24px;
      color: var(--muted);
      background: var(--muted-surface);
    }

    @media (max-width: 980px) {
      .layout { grid-template-columns: 1fr; }
      aside {
        position: relative;
        height: auto;
        border-right: 0;
        border-bottom: 1px solid var(--border);
      }
      main { padding: 18px; }
      .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .grid-2 { grid-template-columns: 1fr; }
      .artifact-grid { grid-template-columns: 1fr; }
      .hero { align-items: flex-start; flex-direction: column; }
    }
    @media (max-width: 560px) {
      h1 { font-size: 25px; }
      .kpis { grid-template-columns: 1fr; }
      .bar-row { grid-template-columns: 96px minmax(0, 1fr) 64px; }
      main { padding: 14px; }
    }
  </style>
</head>
<body>
  <div class="layout">
    <aside>
      <div class="brand">
        <strong>SmartETL Airbnb</strong>
        <span class="muted">Pilotage ETL local</span>
      </div>
      <div id="status" class="status">Chargement des artefacts...</div>
      <button id="runPipeline" class="btn primary">Relancer ETL</button>

      <div class="filter-group">
        <div class="filter-title">Recherche</div>
        <input id="searchInput" class="field" type="search" placeholder="Nom ou quartier">
      </div>

      <div class="filter-group">
        <div class="filter-title">Villes <button id="allCities" class="btn" type="button">Tout</button></div>
        <div id="cityOptions" class="option-stack"></div>
      </div>

      <div class="filter-group">
        <div class="filter-title">Types <button id="allRooms" class="btn" type="button">Tout</button></div>
        <div id="roomOptions" class="option-stack"></div>
      </div>

      <div class="filter-group">
        <div class="filter-title">Prix</div>
        <div class="range-grid">
          <input id="minPrice" class="field" type="number" min="0" placeholder="Min">
          <input id="maxPrice" class="field" type="number" min="0" placeholder="Max">
        </div>
      </div>
    </aside>

    <main>
      <header class="hero">
        <div>
          <h1>Tableau de bord Airbnb ETL</h1>
          <p class="muted">Suivi des volumes, de l'imputation ML, de la qualite et du chargement SQLite a partir des sorties produites par le pipeline.</p>
        </div>
        <div>
          <select id="sortSelect" class="field" aria-label="Tri">
            <option value="price_desc">Prix decroissant</option>
            <option value="price_asc">Prix croissant</option>
            <option value="reviews_desc">Avis decroissants</option>
            <option value="availability_desc">Disponibilite decroissante</option>
          </select>
        </div>
      </header>

      <section id="kpis" class="kpis"></section>

      <nav class="tabs" aria-label="Sections">
        <button class="tab active" data-tab="overview">Vue d'ensemble</button>
        <button class="tab" data-tab="quality">Qualite</button>
        <button class="tab" data-tab="explorer">Explorer</button>
        <button class="tab" data-tab="artifacts">Artefacts</button>
      </nav>

      <section id="overview" class="panel active">
        <div class="grid-2">
          <div>
            <h2>Prix moyen par ville</h2>
            <div id="priceChart" class="chart"></div>
          </div>
          <div>
            <h2>Score qualite</h2>
            <div id="qualityChart" class="chart"></div>
          </div>
        </div>
        <div class="section">
          <h2>Origine des prix</h2>
          <div class="legend" id="sourceLegend"></div>
          <div id="sourceChart" class="chart"></div>
        </div>
        <div class="section">
          <h2>Synthese par ville</h2>
          <div id="summaryTable" class="table-wrap"></div>
        </div>
      </section>

      <section id="quality" class="panel">
        <div class="toolbar">
          <div>
            <h2>Controle qualite</h2>
            <p class="muted">Anomalies, nulls et statistiques de prix en sortie de transformation.</p>
          </div>
        </div>
        <div class="grid-2">
          <div>
            <h3>Anomalies</h3>
            <div id="anomalyChart" class="chart"></div>
          </div>
          <div>
            <h3>Prix moyen controle</h3>
            <div id="priceMeanChart" class="chart"></div>
          </div>
        </div>
        <div class="section">
          <div id="qualityTable" class="table-wrap"></div>
        </div>
      </section>

      <section id="explorer" class="panel">
        <div class="toolbar">
          <div>
            <h2>Exploration des annonces</h2>
            <p class="muted" id="listingNote">Les filtres lateraux s'appliquent a cette vue.</p>
          </div>
          <a id="downloadSelection" class="btn" href="/api/export.csv">Telecharger CSV</a>
        </div>
        <div id="scatterPlot" class="scatter"></div>
        <div class="section">
          <div id="listingTable" class="table-wrap"></div>
        </div>
      </section>

      <section id="artifacts" class="panel">
        <h2>Artefacts du pipeline</h2>
        <div id="artifactCards" class="artifact-grid"></div>
        <div class="section">
          <h2>Rapport ETL</h2>
          <pre id="reportText">Chargement du rapport...</pre>
        </div>
        <div class="section">
          <h2>Journal d'execution</h2>
          <pre id="runLog">Aucune execution lancee depuis l'interface.</pre>
        </div>
      </section>
    </main>
  </div>

  <script>
    const state = {
      dashboard: null,
      rows: [],
      filters: {
        cities: [],
        roomTypes: [],
        minPrice: null,
        maxPrice: null,
        search: "",
        sort: "price_desc",
        limit: 500
      }
    };

    const $ = (id) => document.getElementById(id);
    const sourceColors = {
      observed: "#0f766e",
      mice_imputed: "#2563eb",
      cross_city_median: "#b45309",
      unavailable: "#b91c1c"
    };

    function setStatus(kind, message) {
      const node = $("status");
      node.className = `status ${kind || ""}`;
      node.innerHTML = message;
    }

    function fmtNumber(value, decimals = 0) {
      const number = Number(value);
      if (!Number.isFinite(number)) return "n/a";
      return new Intl.NumberFormat("fr-FR", {
        maximumFractionDigits: decimals,
        minimumFractionDigits: decimals
      }).format(number);
    }

    function escapeHtml(value) {
      return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
    }

    async function requestJson(url, options = {}) {
      const response = await fetch(url, options);
      const text = await response.text();
      let payload;
      try {
        payload = text ? JSON.parse(text) : {};
      } catch {
        payload = { error: text || response.statusText };
      }
      if (!response.ok) {
        throw new Error(payload.error || response.statusText);
      }
      return payload;
    }

    function renderKpis(stats) {
      const items = [
        ["Annonces", fmtNumber(stats.total_rows), "Volume apres filtres"],
        ["Prix moyen", fmtNumber(stats.avg_price, 2), "Moyenne des annonces"],
        ["Prix median", fmtNumber(stats.median_price, 2), "Distribution filtree"],
        ["Prix imputes", fmtNumber(stats.imputed_count), "Valeurs estimees"]
      ];
      $("kpis").innerHTML = items.map(([label, value, note]) => `
        <div class="kpi">
          <div class="kpi-label">${label}</div>
          <div class="kpi-value" title="${escapeHtml(value)}">${escapeHtml(value)}</div>
          <div class="kpi-note">${note}</div>
        </div>
      `).join("");
    }

    function renderOptions(containerId, options, selected, name) {
      const selectedSet = new Set(selected);
      const html = options.map((value) => {
        const id = `${name}-${String(value).replace(/\W+/g, "-")}`;
        return `
          <label class="option" for="${id}">
            <input id="${id}" type="checkbox" value="${escapeHtml(value)}" ${selectedSet.has(value) ? "checked" : ""}>
            <span>${escapeHtml(value)}</span>
          </label>
        `;
      }).join("");
      $(containerId).innerHTML = html || '<div class="muted">Aucune option</div>';
      $(containerId).querySelectorAll("input").forEach((input) => {
        input.addEventListener("change", syncFiltersFromInputs);
      });
    }

    function syncFiltersFromInputs() {
      state.filters.cities = [...$("cityOptions").querySelectorAll("input:checked")].map((input) => input.value);
      state.filters.roomTypes = [...$("roomOptions").querySelectorAll("input:checked")].map((input) => input.value);
      state.filters.minPrice = $("minPrice").value ? Number($("minPrice").value) : null;
      state.filters.maxPrice = $("maxPrice").value ? Number($("maxPrice").value) : null;
      state.filters.search = $("searchInput").value.trim();
      state.filters.sort = $("sortSelect").value;
      loadListings();
    }

    function selectAll(containerId) {
      $(containerId).querySelectorAll("input").forEach((input) => { input.checked = true; });
      syncFiltersFromInputs();
    }

    function buildQuery() {
      const params = new URLSearchParams();
      state.filters.cities.forEach((city) => params.append("city", city));
      state.filters.roomTypes.forEach((room) => params.append("room_type", room));
      if (state.filters.minPrice !== null) params.set("min_price", state.filters.minPrice);
      if (state.filters.maxPrice !== null) params.set("max_price", state.filters.maxPrice);
      if (state.filters.search) params.set("search", state.filters.search);
      params.set("sort", state.filters.sort);
      params.set("limit", state.filters.limit);
      return params;
    }

    function renderTable(containerId, rows, columns) {
      const container = $(containerId);
      if (!rows || rows.length === 0) {
        container.innerHTML = '<div class="empty">Aucune donnee a afficher.</div>';
        return;
      }
      const headers = columns.map((column) => `<th>${escapeHtml(column.label)}</th>`).join("");
      const body = rows.map((row) => `
        <tr>${columns.map((column) => {
          const raw = row[column.key];
          const value = column.format ? column.format(raw, row) : raw;
          return `<td>${escapeHtml(value)}</td>`;
        }).join("")}</tr>
      `).join("");
      container.innerHTML = `<table><thead><tr>${headers}</tr></thead><tbody>${body}</tbody></table>`;
    }

    function renderBarChart(containerId, rows, labelKey, valueKey, color, suffix = "") {
      const container = $(containerId);
      if (!rows || rows.length === 0) {
        container.innerHTML = '<div class="empty">Aucune donnee disponible.</div>';
        return;
      }
      const maxValue = Math.max(...rows.map((row) => Number(row[valueKey]) || 0), 1);
      container.innerHTML = rows.map((row) => {
        const value = Number(row[valueKey]) || 0;
        const width = Math.max(2, Math.round((value / maxValue) * 100));
        return `
          <div class="bar-row">
            <div title="${escapeHtml(row[labelKey])}">${escapeHtml(row[labelKey])}</div>
            <div class="bar-track"><div class="bar-fill" style="width:${width}%; background:${color}"></div></div>
            <div>${fmtNumber(value, value < 10 && value !== 0 ? 2 : 0)}${suffix}</div>
          </div>
        `;
      }).join("");
    }

    function parseDistribution(value) {
      const result = { observed: 0, mice_imputed: 0, cross_city_median: 0, unavailable: 0 };
      String(value || "").split(";").forEach((part) => {
        const pieces = part.split("=");
        if (pieces.length !== 2) return;
        const key = pieces[0].trim();
        if (!(key in result)) return;
        result[key] = Number(pieces[1].replace("%", "").trim()) || 0;
      });
      return result;
    }

    function renderSourceChart(summary) {
      const labels = Object.keys(sourceColors);
      $("sourceLegend").innerHTML = labels.map((label) =>
        `<span><i style="background:${sourceColors[label]}"></i>${label}</span>`
      ).join("");

      $("sourceChart").innerHTML = summary.map((row) => {
        const dist = parseDistribution(row.price_source_distribution);
        const segments = labels.map((label) => {
          const width = Math.max(0, dist[label]);
          return `<span title="${label}: ${fmtNumber(width, 1)}%" style="width:${width}%; background:${sourceColors[label]}"></span>`;
        }).join("");
        return `
          <div class="bar-row">
            <div>${escapeHtml(row.city)}</div>
            <div class="stack">${segments}</div>
            <div>${fmtNumber(dist.observed + dist.mice_imputed + dist.cross_city_median, 0)}%</div>
          </div>
        `;
      }).join("") || '<div class="empty">Aucune distribution disponible.</div>';
    }

    function renderScatter(rows) {
      const container = $("scatterPlot");
      const points = rows
        .map((row) => ({
          city: row.city,
          name: row.name,
          price: Number(row.price),
          lat: Number(row.latitude),
          lon: Number(row.longitude)
        }))
        .filter((row) => Number.isFinite(row.lat) && Number.isFinite(row.lon))
        .slice(0, 500);

      if (points.length === 0) {
        container.innerHTML = '<div class="empty">Coordonnees indisponibles pour la selection.</div>';
        return;
      }

      const lats = points.map((p) => p.lat);
      const lons = points.map((p) => p.lon);
      const minLat = Math.min(...lats);
      const maxLat = Math.max(...lats);
      const minLon = Math.min(...lons);
      const maxLon = Math.max(...lons);
      const pad = 24;
      const width = 900;
      const height = 300;
      const x = (lon) => pad + ((lon - minLon) / Math.max(maxLon - minLon, 0.00001)) * (width - pad * 2);
      const y = (lat) => height - pad - ((lat - minLat) / Math.max(maxLat - minLat, 0.00001)) * (height - pad * 2);
      const circles = points.map((p) => `
        <circle cx="${x(p.lon)}" cy="${y(p.lat)}" r="4" fill="#0f766e" opacity=".62">
          <title>${escapeHtml(p.city)} - ${escapeHtml(p.name)} - ${fmtNumber(p.price, 2)}</title>
        </circle>
      `).join("");
      container.innerHTML = `
        <svg viewBox="0 0 ${width} ${height}" width="100%" height="100%" role="img" aria-label="Projection des annonces par coordonnees">
          <rect x="0" y="0" width="${width}" height="${height}" fill="#f8fafc"></rect>
          <path d="M ${pad} ${height - pad} L ${width - pad} ${height - pad} M ${pad} ${pad} L ${pad} ${height - pad}" stroke="#cbd5e1" stroke-width="1"></path>
          ${circles}
        </svg>
      `;
    }

    function renderDashboard() {
      const payload = state.dashboard;
      const summary = payload.summary || [];
      const quality = payload.quality || [];

      renderBarChart("priceChart", summary, "city", "avg_price", "#0f766e");
      renderBarChart("qualityChart", quality, "city", "quality_score", "#2563eb");
      renderBarChart("anomalyChart", quality, "city", "anomalies", "#b45309");
      renderBarChart("priceMeanChart", quality, "city", "price_mean", "#0f766e");
      renderSourceChart(summary);

      renderTable("summaryTable", summary, [
        { key: "city", label: "Ville" },
        { key: "total_listings", label: "Annonces", format: (v) => fmtNumber(v) },
        { key: "avg_price", label: "Prix moyen", format: (v) => fmtNumber(v, 2) },
        { key: "median_price", label: "Prix median", format: (v) => fmtNumber(v, 2) },
        { key: "imputed_count", label: "Prix imputes", format: (v) => fmtNumber(v) },
        { key: "imputation_warning", label: "Avertissement" }
      ]);
      renderTable("qualityTable", quality, [
        { key: "city", label: "Ville" },
        { key: "rows", label: "Lignes", format: (v) => fmtNumber(v) },
        { key: "quality_score", label: "Score", format: (v) => fmtNumber(v) },
        { key: "anomalies", label: "Anomalies", format: (v) => fmtNumber(v) },
        { key: "null_count", label: "Nulls", format: (v) => fmtNumber(v) },
        { key: "price_mean", label: "Prix moyen", format: (v) => fmtNumber(v, 2) },
        { key: "price_median", label: "Prix median", format: (v) => fmtNumber(v, 2) }
      ]);
      renderArtifacts(payload.artifacts || []);
    }

    function renderArtifacts(artifacts) {
      const downloads = {
        "SQLite": "/download/database",
        "Synthese CSV": "/download/summary",
        "Rapport Markdown": "/download/report"
      };
      $("artifactCards").innerHTML = artifacts.map((item) => {
        const href = downloads[item.name];
        const link = href && item.exists ? `<a href="${href}">Telecharger</a>` : '<span class="muted">Indisponible</span>';
        return `
          <div class="artifact">
            <h3>${escapeHtml(item.name)}</h3>
            <p class="muted">${escapeHtml(item.path)}</p>
            <strong>${item.exists ? "Disponible" : "Manquant"}</strong>
            <p class="muted">${item.size_kb ? `${fmtNumber(item.size_kb, 1)} ko` : ""}</p>
            ${link}
          </div>
        `;
      }).join("");
    }

    function renderListings(payload) {
      const rows = payload.rows || [];
      state.rows = rows;
      renderKpis(payload.stats || {});
      $("listingNote").textContent = `${fmtNumber(payload.stats?.total_rows || 0)} annonce(s) correspondent aux filtres. ${fmtNumber(rows.length)} ligne(s) affichee(s).`;
      renderScatter(rows);
      renderTable("listingTable", rows, [
        { key: "city", label: "Ville" },
        { key: "name", label: "Nom" },
        { key: "neighbourhood", label: "Quartier" },
        { key: "room_type", label: "Type" },
        { key: "price", label: "Prix", format: (v) => fmtNumber(v, 2) },
        { key: "minimum_nights", label: "Nuits min.", format: (v) => fmtNumber(v) },
        { key: "number_of_reviews", label: "Avis", format: (v) => fmtNumber(v) },
        { key: "availability_365", label: "Dispo", format: (v) => fmtNumber(v) },
        { key: "price_source", label: "Source prix" }
      ]);
      $("downloadSelection").href = `/api/export.csv?${buildQuery().toString()}`;
    }

    async function loadDashboard() {
      try {
        const payload = await requestJson("/api/dashboard");
        state.dashboard = payload;
        state.filters.cities = payload.options.cities || [];
        state.filters.roomTypes = payload.options.room_types || [];
        $("minPrice").placeholder = payload.options.price_range.min ?? "Min";
        $("maxPrice").placeholder = payload.options.price_range.max ?? "Max";
        renderOptions("cityOptions", state.filters.cities, state.filters.cities, "city");
        renderOptions("roomOptions", state.filters.roomTypes, state.filters.roomTypes, "room");
        renderDashboard();
        setStatus(payload.has_db ? "ok" : "warn", payload.has_db ? "SQLite charge depuis output/." : "SQLite manquant. Relancez l'ETL.");
        await loadListings();
        await loadReport();
      } catch (error) {
        setStatus("error", escapeHtml(error.message));
      }
    }

    async function loadListings() {
      try {
        const payload = await requestJson(`/api/listings?${buildQuery().toString()}`);
        renderListings(payload);
      } catch (error) {
        setStatus("error", escapeHtml(error.message));
      }
    }

    async function loadReport() {
      try {
        const payload = await requestJson("/api/report");
        $("reportText").textContent = payload.text || "Rapport indisponible.";
      } catch (error) {
        $("reportText").textContent = error.message;
      }
    }

    async function runPipeline() {
      if (!confirm("Relancer le pipeline complet maintenant ?")) return;
      const button = $("runPipeline");
      button.disabled = true;
      setStatus("warn", "Execution ETL en cours...");
      try {
        const payload = await requestJson("/api/run-pipeline", { method: "POST" });
        $("runLog").textContent = payload.log || "Pipeline termine.";
        setStatus("ok", "Pipeline termine. Donnees rafraichies.");
        await loadDashboard();
      } catch (error) {
        $("runLog").textContent = error.message;
        setStatus("error", escapeHtml(error.message));
      } finally {
        button.disabled = false;
      }
    }

    document.querySelectorAll(".tab").forEach((button) => {
      button.addEventListener("click", () => {
        document.querySelectorAll(".tab").forEach((tab) => tab.classList.remove("active"));
        document.querySelectorAll(".panel").forEach((panel) => panel.classList.remove("active"));
        button.classList.add("active");
        $(button.dataset.tab).classList.add("active");
      });
    });

    $("runPipeline").addEventListener("click", runPipeline);
    $("allCities").addEventListener("click", () => selectAll("cityOptions"));
    $("allRooms").addEventListener("click", () => selectAll("roomOptions"));
    ["minPrice", "maxPrice", "sortSelect"].forEach((id) => $(id).addEventListener("change", syncFiltersFromInputs));
    $("searchInput").addEventListener("input", () => {
      clearTimeout(window.__searchTimer);
      window.__searchTimer = setTimeout(syncFiltersFromInputs, 250);
    });

    loadDashboard();
  </script>
</body>
</html>
"""


def _json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    return value


def _send_bytes(
    handler: BaseHTTPRequestHandler,
    status: HTTPStatus,
    body: bytes,
    content_type: str,
    extra_headers: dict[str, str] | None = None,
) -> None:
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    for key, value in (extra_headers or {}).items():
        handler.send_header(key, value)
    handler.end_headers()
    handler.wfile.write(body)


def _send_json(
    handler: BaseHTTPRequestHandler,
    payload: dict[str, Any],
    status: HTTPStatus = HTTPStatus.OK,
) -> None:
    body = json.dumps(payload, ensure_ascii=False, default=_json_default).encode("utf-8")
    _send_bytes(handler, status, body, "application/json; charset=utf-8")


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone()
    return row is not None


def _read_table(table_name: str) -> list[dict[str, Any]]:
    if not DB_PATH.exists():
        return []
    with _connect() as conn:
        if not _table_exists(conn, table_name):
            return []
        rows = conn.execute(f"SELECT * FROM {table_name}").fetchall()
    return [dict(row) for row in rows]


def _read_summary_csv() -> list[dict[str, Any]]:
    if not SUMMARY_CSV_PATH.exists():
        return []
    with SUMMARY_CSV_PATH.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _file_info(name: str, path: Path) -> dict[str, Any]:
    return {
        "name": name,
        "path": str(path.relative_to(ROOT_DIR)),
        "exists": path.exists(),
        "size_kb": round(path.stat().st_size / 1024, 1) if path.exists() and path.is_file() else None,
    }


def _dashboard_payload() -> dict[str, Any]:
    summary = _read_table("city_summary") or _read_summary_csv()
    quality = _read_table("quality_log")
    options = {
        "cities": [],
        "room_types": [],
        "price_range": {"min": None, "max": None},
    }

    if DB_PATH.exists():
        with _connect() as conn:
            if _table_exists(conn, "listings"):
                options["cities"] = [
                    row["city"]
                    for row in conn.execute(
                        "SELECT DISTINCT city FROM listings WHERE city IS NOT NULL ORDER BY city"
                    ).fetchall()
                ]
                options["room_types"] = [
                    row["room_type"]
                    for row in conn.execute(
                        "SELECT DISTINCT room_type FROM listings WHERE room_type IS NOT NULL ORDER BY room_type"
                    ).fetchall()
                ]
                price_range = conn.execute(
                    "SELECT MIN(price) AS min_price, MAX(price) AS max_price FROM listings"
                ).fetchone()
                options["price_range"] = {
                    "min": price_range["min_price"],
                    "max": price_range["max_price"],
                }

    artifacts = [
        _file_info("SQLite", DB_PATH),
        _file_info("Synthese CSV", SUMMARY_CSV_PATH),
        _file_info("Rapport Markdown", REPORT_PATH),
        _file_info("Donnees sources", DATA_DIR),
    ]
    return {
        "has_db": DB_PATH.exists(),
        "summary": summary,
        "quality": quality,
        "options": options,
        "artifacts": artifacts,
    }


def _query_values(params: dict[str, list[str]], key: str) -> list[str]:
    values: list[str] = []
    for value in params.get(key, []):
        values.extend(part.strip() for part in value.split(",") if part.strip())
    return values


def _float_param(params: dict[str, list[str]], key: str) -> float | None:
    values = params.get(key)
    if not values or values[0] == "":
        return None
    try:
        return float(values[0])
    except ValueError:
        return None


def _int_param(params: dict[str, list[str]], key: str, default: int, maximum: int) -> int:
    values = params.get(key)
    if not values:
        return default
    try:
        return max(1, min(int(values[0]), maximum))
    except ValueError:
        return default


def _listing_filters(params: dict[str, list[str]]) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    values: list[Any] = []

    cities = _query_values(params, "city")
    if cities:
        placeholders = ",".join("?" for _ in cities)
        clauses.append(f"city IN ({placeholders})")
        values.extend(cities)

    room_types = _query_values(params, "room_type")
    if room_types:
        placeholders = ",".join("?" for _ in room_types)
        clauses.append(f"room_type IN ({placeholders})")
        values.extend(room_types)

    min_price = _float_param(params, "min_price")
    if min_price is not None:
        clauses.append("price >= ?")
        values.append(min_price)

    max_price = _float_param(params, "max_price")
    if max_price is not None:
        clauses.append("price <= ?")
        values.append(max_price)

    search = params.get("search", [""])[0].strip().lower()
    if search:
        clauses.append("(LOWER(name) LIKE ? OR LOWER(neighbourhood) LIKE ?)")
        needle = f"%{search}%"
        values.extend([needle, needle])

    where_sql = " WHERE " + " AND ".join(clauses) if clauses else ""
    return where_sql, values


def _order_sql(params: dict[str, list[str]]) -> str:
    sort = params.get("sort", ["price_desc"])[0]
    allowed = {
        "price_desc": "price DESC, city ASC",
        "price_asc": "price ASC, city ASC",
        "reviews_desc": "number_of_reviews DESC, price DESC",
        "availability_desc": "availability_365 DESC, price DESC",
    }
    return allowed.get(sort, allowed["price_desc"])


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    midpoint = len(ordered) // 2
    if len(ordered) % 2:
        return float(ordered[midpoint])
    return float((ordered[midpoint - 1] + ordered[midpoint]) / 2)


def _listings_payload(
    params: dict[str, list[str]],
    default_limit: int = 500,
    maximum_limit: int = 2000,
) -> dict[str, Any]:
    if not DB_PATH.exists():
        return {"rows": [], "stats": {"total_rows": 0}}

    limit = _int_param(params, "limit", default=default_limit, maximum=maximum_limit)
    where_sql, values = _listing_filters(params)
    order_sql = _order_sql(params)
    selected_columns = ", ".join(LISTING_COLUMNS)

    with _connect() as conn:
        if not _table_exists(conn, "listings"):
            return {"rows": [], "stats": {"total_rows": 0}}

        stats_row = conn.execute(
            f"""
            SELECT
              COUNT(*) AS total_rows,
              AVG(price) AS avg_price,
              SUM(CASE WHEN price_was_imputed = 1 THEN 1 ELSE 0 END) AS imputed_count,
              COUNT(DISTINCT city) AS city_count,
              COUNT(DISTINCT neighbourhood) AS neighbourhood_count
            FROM listings
            {where_sql}
            """,
            values,
        ).fetchone()
        price_rows = conn.execute(
            f"SELECT price FROM listings {where_sql} AND price IS NOT NULL"
            if where_sql
            else "SELECT price FROM listings WHERE price IS NOT NULL",
            values,
        ).fetchall()
        median_price = _median([float(row["price"]) for row in price_rows if row["price"] is not None])
        rows = conn.execute(
            f"""
            SELECT {selected_columns}
            FROM listings
            {where_sql}
            ORDER BY {order_sql}
            LIMIT ?
            """,
            [*values, limit],
        ).fetchall()

    stats = dict(stats_row)
    stats["median_price"] = median_price
    stats["imputed_count"] = stats.get("imputed_count") or 0
    return {
        "rows": [dict(row) for row in rows],
        "stats": stats,
        "limit": limit,
    }


def _export_csv(params: dict[str, list[str]]) -> bytes:
    payload = _listings_payload(
        {**params, "limit": ["50000"]},
        default_limit=50000,
        maximum_limit=50000,
    )
    rows = payload["rows"]
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=LISTING_COLUMNS)
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")


def _report_payload() -> dict[str, str]:
    if not REPORT_PATH.exists():
        return {"text": ""}
    return {"text": REPORT_PATH.read_text(encoding="utf-8")}


def _run_pipeline_payload() -> dict[str, Any]:
    for path in (ROOT_DIR, SRC_DIR):
        path_str = str(path)
        if path_str not in sys.path:
            sys.path.insert(0, path_str)

    from main import run_pipeline

    log_buffer = io.StringIO()
    with contextlib.redirect_stdout(log_buffer):
        run_pipeline(data_dir=str(DATA_DIR), output_dir=str(OUTPUT_DIR))
    return {"ok": True, "log": log_buffer.getvalue()}


class DashboardHandler(BaseHTTPRequestHandler):
    server_version = "SmartETLAirbnb/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        sys.stdout.write("%s - %s\n" % (self.address_string(), format % args))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)

        try:
            if parsed.path in ("/", "/index.html"):
                _send_bytes(
                    self,
                    HTTPStatus.OK,
                    APP_HTML.encode("utf-8"),
                    "text/html; charset=utf-8",
                )
            elif parsed.path == "/api/dashboard":
                _send_json(self, _dashboard_payload())
            elif parsed.path == "/api/listings":
                _send_json(self, _listings_payload(params))
            elif parsed.path == "/api/export.csv":
                _send_bytes(
                    self,
                    HTTPStatus.OK,
                    _export_csv(params),
                    "text/csv; charset=utf-8",
                    {"Content-Disposition": 'attachment; filename="airbnb_selection.csv"'},
                )
            elif parsed.path == "/api/report":
                _send_json(self, _report_payload())
            elif parsed.path.startswith("/download/"):
                self._handle_download(parsed.path.removeprefix("/download/"))
            elif parsed.path == "/favicon.ico":
                _send_bytes(self, HTTPStatus.NO_CONTENT, b"", "image/x-icon")
            else:
                _send_json(self, {"error": "Route introuvable"}, HTTPStatus.NOT_FOUND)
        except Exception as exc:
            _send_json(self, {"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/api/run-pipeline":
            _send_json(self, {"error": "Route introuvable"}, HTTPStatus.NOT_FOUND)
            return

        try:
            _send_json(self, _run_pipeline_payload())
        except Exception as exc:
            _send_json(self, {"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def _handle_download(self, key: str) -> None:
        if key not in DOWNLOADS:
            _send_json(self, {"error": "Artefact introuvable"}, HTTPStatus.NOT_FOUND)
            return

        path, content_type = DOWNLOADS[key]
        if not path.exists():
            _send_json(self, {"error": "Fichier manquant"}, HTTPStatus.NOT_FOUND)
            return

        guessed = mimetypes.guess_type(path.name)[0]
        headers = {
            "Content-Disposition": f'attachment; filename="{quote(path.name)}"',
        }
        _send_bytes(
            self,
            HTTPStatus.OK,
            path.read_bytes(),
            guessed or content_type,
            headers,
        )


def _port_available(host: str, port: int) -> bool:
    with socket(AF_INET, SOCK_STREAM) as sock:
        return sock.connect_ex((host, port)) != 0


def _pick_port(host: str, requested_port: int) -> int:
    for port in range(requested_port, requested_port + 20):
        if _port_available(host, port):
            return port
    raise RuntimeError(f"Aucun port disponible entre {requested_port} et {requested_port + 19}")


def main() -> None:
    parser = argparse.ArgumentParser(description="SmartETL Airbnb web dashboard")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8501)
    args = parser.parse_args()

    port = _pick_port(args.host, args.port)
    server = ThreadingHTTPServer((args.host, port), DashboardHandler)
    url_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    print(f"SmartETL Airbnb dashboard: http://{url_host}:{port}")
    print("Ctrl+C pour arreter le serveur.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nArret du serveur.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
