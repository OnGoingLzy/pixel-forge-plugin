"""生成可离线打开的素材浏览器。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


CATALOG_TEMPLATE = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="dark">
  <title>Pixel Forge · 像素素材库</title>
  <style>
    :root {
      --page: #121310;
      --panel: #1c1d19;
      --panel-2: #24251f;
      --line: #393a31;
      --text: #f3ead8;
      --muted: #a9a491;
      --faint: #777465;
      --weapons: #ef7056;
      --equipment: #5bc1b3;
      --items: #e4b34c;
      --focus: #fff2c7;
      --stage-a: #262720;
      --stage-b: #303128;
      --stage-border: #44463a;
      --radius: 8px;
    }
    * { box-sizing: border-box; }
    html { background: var(--page); }
    body {
      margin: 0;
      min-width: 320px;
      color: var(--text);
      background: var(--page);
      font-family: "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC",
        "Noto Sans CJK SC", system-ui, sans-serif;
      letter-spacing: 0;
    }
    body[data-bg="dark"] {
      --stage-a: #1a1d20;
      --stage-b: #1a1d20;
    }
    body[data-bg="light"] {
      --stage-a: #d8d2c2;
      --stage-b: #d8d2c2;
      --stage-border: #aaa38f;
    }
    button, input, select { font: inherit; }
    button { color: inherit; }
    .shell {
      width: min(1440px, 100%);
      margin: 0 auto;
      padding: 22px 24px 56px;
    }
    .masthead {
      display: flex;
      align-items: flex-end;
      justify-content: space-between;
      gap: 24px;
      padding: 4px 2px 20px;
      border-bottom: 1px solid var(--line);
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 13px;
      min-width: 0;
    }
    .brand-mark {
      width: 34px;
      height: 34px;
      flex: 0 0 auto;
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 3px;
      padding: 4px;
      background: var(--panel-2);
      border: 1px solid var(--line);
      border-radius: 6px;
    }
    .brand-mark span { border-radius: 1px; }
    .brand-mark span:nth-child(1) { background: var(--weapons); }
    .brand-mark span:nth-child(2) { background: var(--equipment); }
    .brand-mark span:nth-child(3) { background: var(--items); }
    .brand-mark span:nth-child(4) { background: var(--text); }
    .brand-copy { min-width: 0; }
    .brand-copy h1 {
      margin: 0;
      font-size: 21px;
      line-height: 1.1;
      font-weight: 800;
      letter-spacing: 0.04em;
    }
    .brand-copy p {
      margin: 5px 0 0;
      color: var(--muted);
      font-size: 13px;
    }
    .mast-stats {
      display: flex;
      gap: 22px;
      flex-wrap: wrap;
      justify-content: flex-end;
      color: var(--muted);
      font-size: 12px;
      line-height: 1.45;
      text-align: right;
    }
    .mast-stats strong {
      display: block;
      color: var(--text);
      font-size: 16px;
      font-weight: 700;
    }
    .toolbar {
      position: sticky;
      top: 10px;
      z-index: 10;
      display: grid;
      grid-template-columns: minmax(190px, 1.2fr) auto auto auto;
      gap: 10px;
      align-items: end;
      margin: 16px 0 12px;
      padding: 11px;
      background: rgba(28, 29, 25, 0.96);
      border: 1px solid var(--line);
      border-radius: var(--radius);
      backdrop-filter: blur(8px);
    }
    .field { min-width: 0; }
    .field > span,
    .filter-label {
      display: block;
      margin: 0 0 6px 2px;
      color: var(--muted);
      font-size: 11px;
      font-weight: 700;
    }
    .search-input,
    .select-input {
      width: 100%;
      height: 36px;
      color: var(--text);
      background: var(--page);
      border: 1px solid var(--line);
      border-radius: 6px;
      outline: none;
    }
    .search-input { padding: 0 11px; }
    .select-input { padding: 0 30px 0 10px; min-width: 118px; }
    .search-input::placeholder { color: var(--faint); }
    .search-input:focus,
    .select-input:focus,
    .segment button:focus-visible,
    .card:focus-visible,
    .icon-button:focus-visible,
    .zoom-button:focus-visible,
    .copy-button:focus-visible {
      outline: 2px solid var(--focus);
      outline-offset: 2px;
    }
    .segments {
      display: flex;
      gap: 3px;
      padding: 3px;
      background: var(--page);
      border: 1px solid var(--line);
      border-radius: 6px;
      height: 36px;
    }
    .segment {
      border: 0;
      background: transparent;
      color: var(--muted);
      padding: 0 11px;
      border-radius: 4px;
      cursor: pointer;
      white-space: nowrap;
      font-size: 13px;
    }
    .segment:hover { color: var(--text); background: var(--panel-2); }
    .segment[aria-pressed="true"] {
      color: #171813;
      background: var(--text);
      font-weight: 700;
    }
    .list-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding: 4px 2px 10px;
      color: var(--muted);
      font-size: 12px;
    }
    .list-head strong { color: var(--text); }
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(176px, 1fr));
      gap: 12px;
    }
    .card {
      min-width: 0;
      padding: 0;
      overflow: hidden;
      text-align: left;
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: var(--radius);
      cursor: pointer;
      transition: border-color 120ms ease, transform 120ms ease;
    }
    .card:hover {
      border-color: #767563;
      transform: translateY(-1px);
    }
    .sprite-stage {
      height: 148px;
      display: grid;
      place-items: center;
      overflow: hidden;
      border-bottom: 1px solid var(--line);
      background-color: var(--stage-a);
      background-image:
        linear-gradient(45deg, var(--stage-b) 25%, transparent 25%),
        linear-gradient(-45deg, var(--stage-b) 25%, transparent 25%),
        linear-gradient(45deg, transparent 75%, var(--stage-b) 75%),
        linear-gradient(-45deg, transparent 75%, var(--stage-b) 75%);
      background-size: 16px 16px;
      background-position: 0 0, 0 8px, 8px -8px, -8px 0;
    }
    .sprite-stage img,
    .detail-stage img {
      display: block;
      flex: 0 0 auto;
      image-rendering: pixelated;
      image-rendering: crisp-edges;
      filter: drop-shadow(0 5px 7px rgba(0, 0, 0, 0.28));
      user-select: none;
    }
    .card-body { padding: 12px 12px 13px; }
    .card-heading {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 8px;
    }
    .card-name {
      min-width: 0;
      overflow: hidden;
      color: var(--text);
      font-size: 15px;
      line-height: 1.3;
      font-weight: 750;
      white-space: nowrap;
      text-overflow: ellipsis;
    }
    .size-badge {
      flex: 0 0 auto;
      color: var(--muted);
      font-family: Consolas, "SFMono-Regular", monospace;
      font-size: 10px;
    }
    .card-en {
      margin: 2px 0 10px;
      overflow: hidden;
      color: var(--faint);
      font-size: 11px;
      line-height: 1.3;
      white-space: nowrap;
      text-overflow: ellipsis;
    }
    .card-meta {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      color: var(--muted);
      font-size: 11px;
    }
    .cat-label {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      white-space: nowrap;
    }
    .cat-dot {
      width: 7px;
      height: 7px;
      border-radius: 2px;
      background: var(--accent, var(--muted));
    }
    .theme-name {
      overflow: hidden;
      white-space: nowrap;
      text-overflow: ellipsis;
    }
    .empty {
      grid-column: 1 / -1;
      padding: 64px 20px;
      color: var(--muted);
      text-align: center;
      background: var(--panel);
      border: 1px dashed var(--line);
      border-radius: var(--radius);
    }
    dialog {
      width: min(900px, calc(100vw - 28px));
      max-height: calc(100vh - 28px);
      padding: 0;
      color: var(--text);
      background: var(--panel);
      border: 1px solid #555648;
      border-radius: var(--radius);
      box-shadow: 0 22px 70px rgba(0, 0, 0, 0.56);
    }
    dialog::backdrop { background: rgba(7, 8, 6, 0.78); }
    .modal-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding: 13px 15px 13px 18px;
      border-bottom: 1px solid var(--line);
    }
    .modal-title-wrap { min-width: 0; }
    .modal-kicker {
      display: block;
      margin-bottom: 2px;
      color: var(--muted);
      font-size: 10px;
      font-weight: 700;
    }
    .modal-title {
      margin: 0;
      overflow: hidden;
      font-size: 20px;
      font-weight: 800;
      white-space: nowrap;
      text-overflow: ellipsis;
    }
    .icon-button {
      height: 34px;
      padding: 0 12px;
      color: var(--text);
      background: var(--panel-2);
      border: 1px solid var(--line);
      border-radius: 6px;
      cursor: pointer;
      white-space: nowrap;
    }
    .icon-button:hover { border-color: #878674; }
    .modal-body {
      display: grid;
      grid-template-columns: minmax(330px, 1.08fr) minmax(260px, 0.92fr);
      min-height: 430px;
    }
    .inspect-pane {
      padding: 16px;
      border-right: 1px solid var(--line);
    }
    .detail-stage {
      height: 360px;
      display: flex;
      align-items: center;
      justify-content: center;
      overflow: auto;
      background-color: var(--stage-a);
      background-image:
        linear-gradient(45deg, var(--stage-b) 25%, transparent 25%),
        linear-gradient(-45deg, var(--stage-b) 25%, transparent 25%),
        linear-gradient(45deg, transparent 75%, var(--stage-b) 75%),
        linear-gradient(-45deg, transparent 75%, var(--stage-b) 75%);
      background-size: 20px 20px;
      background-position: 0 0, 0 10px, 10px -10px, -10px 0;
      border: 1px solid var(--stage-border);
      border-radius: 6px;
    }
    .zoom-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-top: 11px;
    }
    .zoom-row > span {
      color: var(--muted);
      font-size: 12px;
    }
    .zoom-segments {
      display: flex;
      gap: 3px;
      padding: 3px;
      background: var(--page);
      border: 1px solid var(--line);
      border-radius: 6px;
    }
    .zoom-button {
      min-width: 42px;
      height: 28px;
      padding: 0 8px;
      color: var(--muted);
      background: transparent;
      border: 0;
      border-radius: 4px;
      cursor: pointer;
      font-size: 12px;
    }
    .zoom-button[aria-pressed="true"] {
      color: #171813;
      background: var(--text);
      font-weight: 700;
    }
    .detail-info {
      padding: 18px 19px 20px;
      overflow: auto;
    }
    .detail-desc {
      margin: 0 0 16px;
      color: #d5cdbb;
      font-size: 14px;
      line-height: 1.75;
    }
    .detail-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 8px;
      margin: 0 0 16px;
    }
    .metric {
      padding: 9px 10px;
      background: var(--panel-2);
      border: 1px solid var(--line);
      border-radius: 6px;
    }
    .metric span {
      display: block;
      margin-bottom: 3px;
      color: var(--muted);
      font-size: 10px;
    }
    .metric strong {
      display: block;
      overflow: hidden;
      font-size: 13px;
      white-space: nowrap;
      text-overflow: ellipsis;
    }
    .detail-section { margin-top: 16px; }
    .detail-section h3 {
      margin: 0 0 8px;
      color: var(--muted);
      font-size: 11px;
      font-weight: 700;
    }
    .tag-list {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }
    .tag {
      padding: 4px 8px;
      color: #d9d3c5;
      background: var(--panel-2);
      border: 1px solid var(--line);
      border-radius: 5px;
      font-size: 11px;
    }
    .palette {
      display: flex;
      flex-wrap: wrap;
      gap: 7px;
    }
    .swatch {
      width: 26px;
      height: 26px;
      border: 1px solid rgba(255, 255, 255, 0.24);
      border-radius: 4px;
      box-shadow: inset 0 0 0 1px rgba(0, 0, 0, 0.2);
    }
    .path-row {
      display: flex;
      align-items: stretch;
      gap: 6px;
    }
    .path-value {
      min-width: 0;
      flex: 1;
      overflow-x: auto;
      padding: 8px 9px;
      color: #d9d3c5;
      background: var(--page);
      border: 1px solid var(--line);
      border-radius: 6px;
      font-family: Consolas, "SFMono-Regular", monospace;
      font-size: 11px;
      white-space: nowrap;
    }
    .copy-button {
      height: 34px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      padding: 0 10px;
      color: var(--text);
      background: var(--panel-2);
      border: 1px solid var(--line);
      border-radius: 6px;
      cursor: pointer;
      white-space: nowrap;
      text-decoration: none;
    }
    .copy-button:hover { border-color: #878674; }
    @media (max-width: 980px) {
      .toolbar {
        grid-template-columns: 1fr 1fr;
      }
      .field-search { grid-column: 1 / -1; }
      .field-category { grid-column: 1 / -1; }
      .segments { width: fit-content; max-width: 100%; overflow-x: auto; }
    }
    @media (max-width: 720px) {
      .shell { padding: 16px 14px 44px; }
      .masthead { align-items: flex-start; flex-direction: column; gap: 12px; }
      .mast-stats { justify-content: flex-start; text-align: left; gap: 18px; }
      .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; }
      .sprite-stage { height: 132px; }
      .card-body { padding: 10px; }
      .modal-body { grid-template-columns: 1fr; }
      .inspect-pane { border-right: 0; border-bottom: 1px solid var(--line); }
      .detail-stage { height: 310px; }
      .zoom-row { align-items: flex-start; flex-direction: column; }
    }
    @media (max-width: 420px) {
      .toolbar { grid-template-columns: 1fr; }
      .field-search, .field-category { grid-column: auto; }
      .grid { grid-template-columns: 1fr; }
      .sprite-stage { height: 156px; }
    }
    @media (prefers-reduced-motion: reduce) {
      * { transition: none !important; }
    }
  </style>
</head>
<body data-bg="checker">
  <div class="shell">
    <header class="masthead">
      <div class="brand">
        <div class="brand-mark" aria-hidden="true"><span></span><span></span><span></span><span></span></div>
        <div class="brand-copy">
          <h1>PIXEL FORGE</h1>
          <p>像素素材库</p>
        </div>
      </div>
      <div class="mast-stats" aria-label="素材包摘要">
        <div><strong id="stat-total">0</strong>透明 PNG</div>
        <div><strong>16–64 px</strong>宽高范围</div>
        <div><strong id="stat-categories">0</strong><span id="stat-category-labels">分类统计</span></div>
      </div>
    </header>

    <section class="toolbar" aria-label="素材筛选">
      <label class="field field-search">
        <span>搜索</span>
        <input id="search" class="search-input" type="search" autocomplete="off"
          placeholder="名称、ID 或标签">
      </label>
      <div class="field field-category">
        <span class="filter-label">分类</span>
        <div class="segments" id="category-filter" role="group" aria-label="按分类筛选"></div>
      </div>
      <label class="field">
        <span>尺寸</span>
        <select id="size-filter" class="select-input"></select>
      </label>
      <label class="field">
        <span>预览背景</span>
        <select id="bg-filter" class="select-input">
          <option value="checker">透明棋盘</option>
          <option value="dark">深色</option>
          <option value="light">浅色</option>
        </select>
      </label>
    </section>

    <div class="list-head">
      <span><strong id="result-count">0</strong> 件素材</span>
      <span>点击卡片查看像素细节与配色</span>
    </div>
    <section id="grid" class="grid" aria-live="polite"></section>
  </div>

  <dialog id="inspector" aria-labelledby="modal-title">
    <div class="modal-head">
      <div class="modal-title-wrap">
        <span id="modal-kicker" class="modal-kicker"></span>
        <h2 id="modal-title" class="modal-title"></h2>
      </div>
      <button id="modal-close" class="icon-button" type="button">关闭</button>
    </div>
    <div class="modal-body">
      <div class="inspect-pane">
        <div class="detail-stage" id="detail-stage">
          <img id="detail-image" alt="">
        </div>
        <div class="zoom-row">
          <span>像素倍率</span>
          <div class="zoom-segments" id="zoom-controls" role="group" aria-label="缩放倍率"></div>
        </div>
      </div>
      <aside class="detail-info">
        <p id="detail-desc" class="detail-desc"></p>
        <div class="detail-grid">
          <div class="metric"><span>原始尺寸</span><strong id="metric-size"></strong></div>
          <div class="metric"><span>逻辑网格</span><strong id="metric-logical"></strong></div>
          <div class="metric"><span>主题</span><strong id="metric-theme"></strong></div>
          <div class="metric"><span>像素颜色</span><strong id="metric-colors"></strong></div>
        </div>
        <div class="detail-section">
          <h3>标签</h3>
          <div id="detail-tags" class="tag-list"></div>
        </div>
        <div class="detail-section">
          <h3>调色板</h3>
          <div id="detail-palette" class="palette"></div>
        </div>
        <div class="detail-section">
          <h3>相对路径</h3>
          <div class="path-row">
            <code id="detail-path" class="path-value"></code>
            <button id="copy-path" class="copy-button" type="button">复制</button>
          </div>
        </div>
        <div class="detail-section" id="detail-source-section" hidden>
          <h3>模型参考图</h3>
          <div class="path-row">
            <code id="detail-reference" class="path-value"></code>
            <a id="open-reference" class="copy-button" target="_blank" rel="noopener">打开原图</a>
          </div>
        </div>
      </aside>
    </div>
  </dialog>

  <noscript>此页面需要启用 JavaScript 才能筛选与查看素材。</noscript>
  <script id="pack-data" type="application/json">__PAYLOAD__</script>
  <script>
    (() => {
      const payload = JSON.parse(document.getElementById("pack-data").textContent);
      const assets = payload.assets;
      const state = {
        category: "all",
        query: "",
        size: "all",
        active: null,
        zoom: "auto"
      };
      const grid = document.getElementById("grid");
      const resultCount = document.getElementById("result-count");
      const categoryFilter = document.getElementById("category-filter");
      const sizeFilter = document.getElementById("size-filter");
      const bgFilter = document.getElementById("bg-filter");
      const searchInput = document.getElementById("search");
      const dialog = document.getElementById("inspector");
      const detailImage = document.getElementById("detail-image");
      const detailStage = document.getElementById("detail-stage");
      const zoomControls = document.getElementById("zoom-controls");
      const pathValue = document.getElementById("detail-path");
      const copyButton = document.getElementById("copy-path");
      const detailSourceSection = document.getElementById("detail-source-section");
      const detailReference = document.getElementById("detail-reference");
      const openReference = document.getElementById("open-reference");

      document.getElementById("stat-total").textContent = String(assets.length);
      const categoryTotals = payload.totals.by_category || {};
      const categoryLabels = payload.category_labels || {};
      const categoryColors = payload.category_colors || {};
      assets.forEach(asset => {
        if (!categoryLabels[asset.category]) {
          categoryLabels[asset.category] = asset.category_label || asset.category;
        }
      });
      const categoryOrder = Object.keys(categoryLabels).filter(
        category => (categoryTotals[category] || 0) > 0
          || assets.some(asset => asset.category === category)
      );
      document.getElementById("stat-categories").textContent =
        categoryOrder.map(category => categoryTotals[category] || 0).join(" / ") || "0";
      document.getElementById("stat-category-labels").textContent =
        categoryOrder.map(category => categoryLabels[category] || category).join(" / ") || "分类统计";

      function autoScale(asset, maxWidth, maxHeight) {
        return Math.max(1, Math.floor(Math.min(maxWidth / asset.width, maxHeight / asset.height)));
      }

      function categoryCount(category) {
        return category === "all"
          ? assets.length
          : assets.filter(asset => asset.category === category).length;
      }

      function renderCategoryButtons() {
        const options = [
          ["all", "全部"],
          ...categoryOrder.map(category => [
            category,
            categoryLabels[category] || category
          ])
        ];
        const fragment = document.createDocumentFragment();
        options.forEach(([key, label]) => {
          const button = document.createElement("button");
          button.type = "button";
          button.className = "segment";
          button.dataset.category = key;
          button.textContent = `${label} ${categoryCount(key)}`;
          button.setAttribute("aria-pressed", String(state.category === key));
          button.addEventListener("click", () => {
            state.category = key;
            renderCategoryButtons();
            renderGrid();
          });
          fragment.appendChild(button);
        });
        categoryFilter.replaceChildren(fragment);
      }

      function renderSizeOptions() {
        const counts = new Map();
        assets.forEach(asset => {
          counts.set(asset.size, (counts.get(asset.size) || 0) + 1);
        });
        const sizes = [...counts.entries()].sort((a, b) => {
          const aw = Number(a[0].split("x")[0]);
          const ah = Number(a[0].split("x")[1]);
          const bw = Number(b[0].split("x")[0]);
          const bh = Number(b[0].split("x")[1]);
          return aw * ah - bw * bh || aw - bw;
        });
        const allOption = document.createElement("option");
        allOption.value = "all";
        allOption.textContent = `全部尺寸 (${assets.length})`;
        sizeFilter.appendChild(allOption);
        sizes.forEach(([size, count]) => {
          const option = document.createElement("option");
          option.value = size;
          option.textContent = `${size.replace("x", "×")} (${count})`;
          sizeFilter.appendChild(option);
        });
      }

      function filteredAssets() {
        const query = state.query.trim().toLowerCase();
        return assets.filter(asset => {
          if (state.category !== "all" && asset.category !== state.category) return false;
          if (state.size !== "all" && asset.size !== state.size) return false;
          if (!query) return true;
          const haystack = [
            asset.name,
            asset.english_name,
            asset.id,
            asset.theme_label,
            asset.category_label,
            ...asset.tags
          ].join(" ").toLowerCase();
          return haystack.includes(query);
        });
      }

      function makeCard(asset) {
        const card = document.createElement("button");
        card.type = "button";
        card.className = "card";
        const accent = categoryColors[asset.category] || "#e4b34c";
        card.style.setProperty("--accent", accent);
        card.setAttribute("aria-label", `查看 ${asset.name}，${asset.size} 像素`);
        card.addEventListener("click", () => openInspector(asset));

        const stage = document.createElement("div");
        stage.className = "sprite-stage";
        const image = document.createElement("img");
        image.src = asset.file;
        image.alt = "";
        image.draggable = false;
        const scale = autoScale(asset, 132, 132);
        image.style.width = `${asset.width * scale}px`;
        image.style.height = `${asset.height * scale}px`;
        stage.appendChild(image);

        const body = document.createElement("div");
        body.className = "card-body";
        const heading = document.createElement("div");
        heading.className = "card-heading";
        const name = document.createElement("span");
        name.className = "card-name";
        name.textContent = asset.name;
        const size = document.createElement("span");
        size.className = "size-badge";
        size.textContent = asset.size.replace("x", "×");
        heading.append(name, size);

        const english = document.createElement("div");
        english.className = "card-en";
        english.textContent = asset.english_name;

        const meta = document.createElement("div");
        meta.className = "card-meta";
        const category = document.createElement("span");
        category.className = "cat-label";
        const dot = document.createElement("i");
        dot.className = "cat-dot";
        dot.setAttribute("aria-hidden", "true");
        dot.style.background = accent;
        category.append(dot, document.createTextNode(asset.category_label));
        const theme = document.createElement("span");
        theme.className = "theme-name";
        theme.textContent = `#${asset.theme}`;
        meta.append(category, theme);

        body.append(heading, english, meta);
        card.append(stage, body);
        return card;
      }

      function renderGrid() {
        const visible = filteredAssets();
        const fragment = document.createDocumentFragment();
        visible.forEach(asset => fragment.appendChild(makeCard(asset)));
        if (!visible.length) {
          const empty = document.createElement("div");
          empty.className = "empty";
          empty.textContent = "没有符合当前条件的素材";
          fragment.appendChild(empty);
        }
        grid.replaceChildren(fragment);
        resultCount.textContent = `${visible.length} / ${assets.length}`;
      }

      function renderZoomButtons() {
        const options = [
          ["auto", "自动"],
          [1, "1×"],
          [2, "2×"],
          [4, "4×"],
          [6, "6×"]
        ];
        const fragment = document.createDocumentFragment();
        options.forEach(([value, label]) => {
          const button = document.createElement("button");
          button.type = "button";
          button.className = "zoom-button";
          button.textContent = label;
          button.setAttribute("aria-pressed", String(String(state.zoom) === String(value)));
          button.addEventListener("click", () => {
            state.zoom = value;
            renderZoomButtons();
            applyDetailScale();
          });
          fragment.appendChild(button);
        });
        zoomControls.replaceChildren(fragment);
      }

      function applyDetailScale() {
        if (!state.active) return;
        const asset = state.active;
        const scale = state.zoom === "auto"
          ? autoScale(asset, 316, 316)
          : Number(state.zoom);
        detailImage.style.width = `${asset.width * scale}px`;
        detailImage.style.height = `${asset.height * scale}px`;
      }

      function openInspector(asset) {
        state.active = asset;
        state.zoom = "auto";
        document.getElementById("modal-kicker").textContent =
          `${asset.category_label} / ${asset.id}`;
        document.getElementById("modal-title").textContent = asset.name;
        detailImage.src = asset.file;
        detailImage.alt = `${asset.name} 像素图标`;
        document.getElementById("detail-desc").textContent = asset.description;
        document.getElementById("metric-size").textContent =
          `${asset.width} × ${asset.height} px`;
        document.getElementById("metric-logical").textContent =
          `${asset.logical_width} × ${asset.logical_height} · ${asset.scale}×`;
        document.getElementById("metric-theme").textContent = asset.theme_label;
        document.getElementById("metric-colors").textContent = `${asset.palette_count} 色`;
        const tags = document.getElementById("detail-tags");
        tags.replaceChildren(...asset.tags.map(tag => {
          const node = document.createElement("span");
          node.className = "tag";
          node.textContent = tag;
          return node;
        }));
        const palette = document.getElementById("detail-palette");
        palette.replaceChildren(...asset.colors.slice(0, 20).map(color => {
          const swatch = document.createElement("span");
          swatch.className = "swatch";
          swatch.style.background = color.hex;
          swatch.title = `${color.hex} · ${color.pixels} px`;
          swatch.setAttribute("aria-label", `${color.hex}，${color.pixels} 像素`);
          return swatch;
        }));
        pathValue.textContent = asset.file;
        if (asset.source && asset.source.reference_file) {
          detailReference.textContent = asset.source.reference_file;
          openReference.href = asset.source.reference_file;
          detailSourceSection.hidden = false;
        } else {
          detailReference.textContent = "";
          openReference.removeAttribute("href");
          detailSourceSection.hidden = true;
        }
        copyButton.textContent = "复制";
        renderZoomButtons();
        applyDetailScale();
        detailStage.scrollLeft = 0;
        detailStage.scrollTop = 0;
        dialog.showModal();
      }

      async function copyPath() {
        if (!state.active) return;
        const text = state.active.file;
        try {
          await navigator.clipboard.writeText(text);
          copyButton.textContent = "已复制";
        } catch (_) {
          const range = document.createRange();
          range.selectNodeContents(pathValue);
          const selection = window.getSelection();
          selection.removeAllRanges();
          selection.addRange(range);
          copyButton.textContent = "已选中";
        }
        window.setTimeout(() => { copyButton.textContent = "复制"; }, 1400);
      }

      searchInput.addEventListener("input", event => {
        state.query = event.target.value;
        renderGrid();
      });
      sizeFilter.addEventListener("change", event => {
        state.size = event.target.value;
        renderGrid();
      });
      bgFilter.addEventListener("change", event => {
        document.body.dataset.bg = event.target.value;
      });
      document.getElementById("modal-close").addEventListener("click", () => dialog.close());
      dialog.addEventListener("click", event => {
        if (event.target === dialog) dialog.close();
      });
      copyButton.addEventListener("click", copyPath);

      renderCategoryButtons();
      renderSizeOptions();
      renderGrid();
    })();
  </script>
</body>
</html>
"""


def write_catalog_html(output: Path, manifest: dict[str, Any]) -> str:
    """把清单数据内嵌进 HTML，确保通过 file:// 也能直接打开。"""

    payload = {
        "size_policy": manifest["size_policy"],
        "category_labels": manifest.get("category_labels", {}),
        "category_colors": manifest.get("category_colors", {}),
        "totals": manifest["totals"],
        "assets": manifest["assets"],
    }
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )
    html = CATALOG_TEMPLATE.replace("__PAYLOAD__", encoded)
    destination = output / "catalog.html"
    destination.write_text(html, encoding="utf-8")
    return destination.name


__all__ = ["write_catalog_html"]

