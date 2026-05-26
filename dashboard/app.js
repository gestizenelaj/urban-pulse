// Author: Orgest Zenelaj 

const state = {
  view: "overview",
  borough: "All",
  mapMetric: "rate_per_10k"
};

const store = {
  summary: null,
  records: [],
  communityMetrics: [],
  network: { nodes: [], links: [] },
  geo: { type: "FeatureCollection", features: [] }
};

const colors = {
  Borough: "#4a6fa5",
  Agency: "#277c78",
  Complaint: "#b98024",
  Status: "#b6465f",
  Community: "#4a6fa5",
  Housing: "#b6465f",
  Noise: "#7c5c9b",
  Sanitation: "#5d7f37",
  Mobility: "#277c78",
  "Animals and Pests": "#8b6f47",
  Environment: "#3c8dad",
  "Public Safety": "#a24d36",
  "Other Civic Services": "#6f6a61"
};

const boroughCodes = {
  "Manhattan": 1,
  "Bronx": 2,
  "Brooklyn": 3,
  "Queens": 4,
  "Staten Island": 5
};

let activeSimulation = null;

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    "\"": "&quot;",
    "'": "&#039;"
  })[char]);
}

function truncate(value, length = 28) {
  const text = String(value ?? "");
  return text.length > length ? `${text.slice(0, length - 1)}...` : text;
}

function number(value) {
  return d3.format(",")(Math.round(+value || 0));
}

function oneDecimal(value) {
  return Number.isFinite(+value) ? d3.format(".1f")(+value) : "n/a";
}

function showTooltip(event, content) {
  d3.select("#tooltip")
    .style("opacity", 1)
    .style("left", `${event.clientX}px`)
    .style("top", `${event.clientY}px`)
    .html(content);
}

function hideTooltip() {
  d3.select("#tooltip").style("opacity", 0);
}

function setStatus(message) {
  const el = document.querySelector("#status");
  if (el) el.textContent = message;
}

function emptyChart(selector, message) {
  const el = document.querySelector(selector);
  el.innerHTML = `<div class="empty">${escapeHtml(message)}</div>`;
}

async function loadJson(path) {
  const response = await fetch(path);
  if (!response.ok) {
    throw new Error(`${path} returned ${response.status}`);
  }
  return response.json();
}

async function init() {
  if (!window.d3) {
    setStatus("D3 could not load. Start the dashboard with internet access or vendor D3 locally.");
    return;
  }

  try {
    const [summary, records, communityMetrics, network, geo] = await Promise.all([
      loadJson("data/summary.json"),
      loadJson("data/records.json"),
      loadJson("data/community_metrics.json"),
      loadJson("data/network.json"),
      loadJson("data/community_districts.geojson")
    ]);
    store.summary = summary;
    store.records = records;
    store.communityMetrics = communityMetrics;
    store.network = network;
    store.geo = geo;
    setupControls();
    setupTabs();
    setStatus(`Loaded ${number(summary.rows_analyzed)} NYC 311 records from ${summary.date_min} to ${summary.date_max}.`);
    renderActive();
  } catch (error) {
    setStatus(`Could not load dashboard data: ${error.message}. Run src/process_data.py first, then serve the dashboard over http://localhost.`);
  }
}

function setupControls() {
  const boroughs = Array.from(new Set(store.records.map(d => d.borough)))
    .filter(d => d && d !== "Unspecified")
    .sort((a, b) => a.localeCompare(b));
  const select = d3.select("#borough-filter");
  select.selectAll("option.dynamic")
    .data(boroughs)
    .join("option")
    .attr("class", "dynamic")
    .attr("value", d => d)
    .text(d => d);

  select.on("change", event => {
    state.borough = event.target.value;
    renderActive();
  });

  d3.select("#map-metric").on("change", event => {
    state.mapMetric = event.target.value;
    if (state.view === "map") renderMap();
  });

  d3.select("#reset-filters").on("click", () => {
    state.borough = "All";
    state.mapMetric = "rate_per_10k";
    document.querySelector("#borough-filter").value = "All";
    document.querySelector("#map-metric").value = "rate_per_10k";
    renderActive();
  });
}

function setupTabs() {
  d3.selectAll(".tab").on("click", event => {
    state.view = event.currentTarget.dataset.view;
    d3.selectAll(".tab").classed("active", false);
    d3.select(event.currentTarget).classed("active", true);
    d3.selectAll(".view").classed("active", false);
    d3.select(`#view-${state.view}`).classed("active", true);
    renderActive();
  });
}

function filteredRecords() {
  if (state.borough === "All") return store.records;
  return store.records.filter(d => d.borough === state.borough);
}

function rollup(records, key, valueName = "requests") {
  return Array.from(d3.rollup(records, values => values.length, d => d[key]), ([name, value]) => ({
    name,
    [valueName]: value
  })).sort((a, b) => d3.descending(a[valueName], b[valueName]));
}

function medianResponse(records) {
  const values = records.map(d => +d.response_hours).filter(Number.isFinite);
  return values.length ? d3.median(values) : null;
}

function renderActive() {
  if (activeSimulation) {
    activeSimulation.stop();
    activeSimulation = null;
  }
  if (state.view === "overview") renderOverview();
  if (state.view === "flows") renderSankey();
  if (state.view === "network") renderNetwork();
  if (state.view === "map") renderMap();
  if (state.view === "time") renderTime();
}

function renderOverview() {
  const records = filteredRecords();
  const topComplaint = rollup(records, "complaint_type")[0];
  const topAgency = rollup(records, "agency")[0];
  const topCategory = rollup(records, "category")[0];
  const med = medianResponse(records);
  const metrics = [
    { label: "Requests", value: number(records.length), note: state.borough },
    { label: "Complaint types", value: number(new Set(records.map(d => d.complaint_type)).size), note: truncate(topComplaint?.name || "n/a", 34) },
    { label: "Agencies", value: number(new Set(records.map(d => d.agency)).size), note: truncate(topAgency?.name || "n/a", 34) },
    { label: "Median response", value: `${oneDecimal(med)}h`, note: "Closed request duration" },
    { label: "Leading category", value: truncate(topCategory?.name || "n/a", 18), note: `${number(topCategory?.requests || 0)} requests` }
  ];

  d3.select("#metric-grid")
    .selectAll(".metric")
    .data(metrics)
    .join("article")
    .attr("class", "metric")
    .html(d => `<span>${escapeHtml(d.label)}</span><strong>${escapeHtml(d.value)}</strong><small>${escapeHtml(d.note)}</small>`);

  renderHorizontalBars("#top-complaints-chart", rollup(records, "complaint_type").slice(0, 14), {
    label: "name",
    value: "requests",
    color: colors.Complaint
  });
  renderHorizontalBars("#top-agencies-chart", rollup(records, "agency").slice(0, 14), {
    label: "name",
    value: "requests",
    color: colors.Agency
  });
}

function renderHorizontalBars(selector, rows, options) {
  const el = document.querySelector(selector);
  el.innerHTML = "";
  if (!rows.length) {
    emptyChart(selector, "No data for this filter.");
    return;
  }
  const width = Math.max(360, el.clientWidth);
  const height = Math.max(300, el.clientHeight);
  const margin = { top: 18, right: 68, bottom: 26, left: 170 };
  const innerWidth = width - margin.left - margin.right;
  const innerHeight = height - margin.top - margin.bottom;
  const y = d3.scaleBand().domain(rows.map(d => d[options.label])).range([0, innerHeight]).padding(0.22);
  const x = d3.scaleLinear().domain([0, d3.max(rows, d => +d[options.value]) || 1]).nice().range([0, innerWidth]);
  const svg = d3.select(el).append("svg").attr("viewBox", `0 0 ${width} ${height}`);
  const g = svg.append("g").attr("transform", `translate(${margin.left},${margin.top})`);

  g.append("g")
    .attr("class", "axis")
    .call(d3.axisLeft(y).tickFormat(d => truncate(d, 22)).tickSize(0))
    .call(axis => axis.select(".domain").remove());

  g.append("g")
    .attr("class", "axis")
    .attr("transform", `translate(0,${innerHeight})`)
    .call(d3.axisBottom(x).ticks(4).tickFormat(d3.format("~s")));

  g.selectAll("rect")
    .data(rows)
    .join("rect")
    .attr("x", 0)
    .attr("y", d => y(d[options.label]))
    .attr("width", d => x(+d[options.value]))
    .attr("height", y.bandwidth())
    .attr("rx", 4)
    .attr("fill", options.color)
    .on("mousemove", (event, d) => showTooltip(event, `<strong>${escapeHtml(d[options.label])}</strong><br>${number(d[options.value])} requests`))
    .on("mouseleave", hideTooltip);

  g.selectAll(".value")
    .data(rows)
    .join("text")
    .attr("class", "value")
    .attr("x", d => x(+d[options.value]) + 6)
    .attr("y", d => y(d[options.label]) + y.bandwidth() / 2 + 4)
    .attr("font-size", 12)
    .attr("fill", "#3b3934")
    .text(d => number(d[options.value]));
}

function topSet(records, key, count) {
  return new Set(rollup(records, key).slice(0, count).map(d => d.name));
}

function buildSankey(records) {
  const topAgencies = topSet(records, "agency", 12);
  const topComplaints = topSet(records, "complaint_type", 18);
  const nodes = new Map();
  const links = new Map();

  function node(stage, name) {
    const id = `${stage}:${name}`;
    if (!nodes.has(id)) nodes.set(id, { id, name, stage });
    return id;
  }

  function add(sourceStage, sourceName, targetStage, targetName) {
    const source = node(sourceStage, sourceName);
    const target = node(targetStage, targetName);
    const id = `${source}->${target}`;
    const item = links.get(id) || { source, target, value: 0 };
    item.value += 1;
    links.set(id, item);
  }

  for (const d of records) {
    const agency = topAgencies.has(d.agency) ? d.agency : "Other agencies";
    const complaint = topComplaints.has(d.complaint_type) ? d.complaint_type : "Other complaint types";
    add("Borough", d.borough || "Unspecified", "Agency", agency);
    add("Agency", agency, "Complaint", complaint);
    add("Complaint", complaint, "Status", d.status || "Unknown");
  }
  return { nodes: Array.from(nodes.values()), links: Array.from(links.values()).filter(d => d.value > 2) };
}

function renderSankey() {
  const el = document.querySelector("#sankey-chart");
  el.innerHTML = "";
  if (!d3.sankey) {
    emptyChart("#sankey-chart", "d3-sankey could not load.");
    return;
  }
  const records = filteredRecords();
  if (!records.length) {
    emptyChart("#sankey-chart", "No records for this filter.");
    return;
  }
  const width = Math.max(760, el.clientWidth);
  const height = Math.max(520, el.clientHeight);
  const graph = buildSankey(records);
  const svg = d3.select(el).append("svg").attr("viewBox", `0 0 ${width} ${height}`);
  const sankey = d3.sankey()
    .nodeId(d => d.id)
    .nodeWidth(16)
    .nodePadding(10)
    .extent([[12, 16], [width - 12, height - 18]]);
  const layout = sankey({
    nodes: graph.nodes.map(d => ({ ...d })),
    links: graph.links.map(d => ({ ...d }))
  });

  svg.append("g")
    .attr("fill", "none")
    .selectAll("path")
    .data(layout.links)
    .join("path")
    .attr("d", d3.sankeyLinkHorizontal())
    .attr("stroke", d => colors[d.source.stage] || "#888")
    .attr("stroke-width", d => Math.max(1, d.width))
    .attr("stroke-opacity", 0.28)
    .on("mousemove", (event, d) => showTooltip(event, `<strong>${escapeHtml(d.source.name)} -> ${escapeHtml(d.target.name)}</strong><br>${number(d.value)} requests`))
    .on("mouseleave", hideTooltip);

  const node = svg.append("g")
    .selectAll("g")
    .data(layout.nodes)
    .join("g");

  node.append("rect")
    .attr("x", d => d.x0)
    .attr("y", d => d.y0)
    .attr("height", d => Math.max(1, d.y1 - d.y0))
    .attr("width", d => d.x1 - d.x0)
    .attr("rx", 3)
    .attr("fill", d => colors[d.stage] || "#777")
    .on("mousemove", (event, d) => showTooltip(event, `<strong>${escapeHtml(d.name)}</strong><br>${escapeHtml(d.stage)}<br>${number(d.value)} requests`))
    .on("mouseleave", hideTooltip);

  node.append("text")
    .attr("x", d => d.x0 < width / 2 ? d.x1 + 6 : d.x0 - 6)
    .attr("y", d => (d.y1 + d.y0) / 2)
    .attr("dy", "0.35em")
    .attr("text-anchor", d => d.x0 < width / 2 ? "start" : "end")
    .attr("class", "node-label")
    .attr("fill", "#26231f")
    .text(d => truncate(d.name, 24));
}

function renderNetwork() {
  const el = document.querySelector("#network-chart");
  el.innerHTML = "";
  let links = store.network.links.map(d => ({ ...d }));
  let nodeIds = new Set(links.flatMap(d => [d.source, d.target]));
  let nodes = store.network.nodes.filter(d => nodeIds.has(d.id)).map(d => ({ ...d }));

  if (state.borough !== "All") {
    const communityIds = new Set(nodes.filter(d => d.kind === "Community" && d.group === state.borough).map(d => d.id));
    links = links.filter(d => communityIds.has(d.source) || communityIds.has(d.target));
    nodeIds = new Set(links.flatMap(d => [d.source, d.target]));
    nodes = nodes.filter(d => nodeIds.has(d.id));
  }

  if (!nodes.length) {
    emptyChart("#network-chart", "No network nodes for this filter.");
    return;
  }

  const width = Math.max(760, el.clientWidth);
  const height = Math.max(520, el.clientHeight);
  const svg = d3.select(el).append("svg").attr("viewBox", `0 0 ${width} ${height}`);
  const maxWeight = d3.max(links, d => +d.weight) || 1;
  const radius = d3.scaleSqrt().domain([0, d3.max(nodes, d => +d.value) || 1]).range([5, 22]);

  const link = svg.append("g")
    .attr("stroke", "#9b9284")
    .attr("stroke-opacity", 0.25)
    .selectAll("line")
    .data(links)
    .join("line")
    .attr("stroke-width", d => 0.7 + (+d.weight / maxWeight) * 4);

  const node = svg.append("g")
    .selectAll("circle")
    .data(nodes)
    .join("circle")
    .attr("r", d => radius(+d.value))
    .attr("fill", d => d.kind === "Community" ? colors.Community : (colors[d.group] || "#777"))
    .attr("stroke", "#fff")
    .attr("stroke-width", 1.5)
    .call(dragBehavior())
    .on("mousemove", (event, d) => showTooltip(event, `<strong>${escapeHtml(d.label)}</strong><br>${escapeHtml(d.kind)}<br>${number(d.value)} linked requests<br>centrality ${oneDecimal((+d.pagerank || 0) * 100)}`))
    .on("mouseleave", hideTooltip);

  const labelNodes = nodes
    .slice()
    .sort((a, b) => d3.descending(+a.value, +b.value))
    .slice(0, 24);

  const labels = svg.append("g")
    .selectAll("text")
    .data(labelNodes)
    .join("text")
    .attr("class", "node-label")
    .attr("font-size", 11)
    .attr("fill", "#2b2925")
    .text(d => truncate(d.label, 22));

  activeSimulation = d3.forceSimulation(nodes)
    .force("link", d3.forceLink(links).id(d => d.id).distance(d => d.kind === "Community" ? 120 : 92).strength(0.14))
    .force("charge", d3.forceManyBody().strength(-120))
    .force("center", d3.forceCenter(width / 2, height / 2))
    .force("collision", d3.forceCollide().radius(d => radius(+d.value) + 4))
    .on("tick", () => {
      link
        .attr("x1", d => d.source.x)
        .attr("y1", d => d.source.y)
        .attr("x2", d => d.target.x)
        .attr("y2", d => d.target.y);
      node
        .attr("cx", d => d.x)
        .attr("cy", d => d.y);
      labels
        .attr("x", d => d.x + radius(+d.value) + 4)
        .attr("y", d => d.y + 4);
    });
}

function dragBehavior() {
  return d3.drag()
    .on("start", (event, d) => {
      if (!event.active && activeSimulation) activeSimulation.alphaTarget(0.3).restart();
      d.fx = d.x;
      d.fy = d.y;
    })
    .on("drag", (event, d) => {
      d.fx = event.x;
      d.fy = event.y;
    })
    .on("end", (event, d) => {
      if (!event.active && activeSimulation) activeSimulation.alphaTarget(0);
      d.fx = null;
      d.fy = null;
    });
}

function renderMap() {
  const el = document.querySelector("#map-chart");
  el.innerHTML = "";
  const features = store.geo.features || [];
  if (!features.length) {
    const rows = communityRows().slice(0, 18).map(d => ({
      name: d.community_label,
      requests: +d[state.mapMetric] || 0
    }));
    renderHorizontalBars("#map-chart", rows, { label: "name", value: "requests", color: colors.Blue || "#4a6fa5" });
    return;
  }
  const metricMap = new Map(store.communityMetrics.map(d => [String(d.boro_cd), d]));
  const selectedCode = state.borough === "All" ? null : boroughCodes[state.borough];
  const width = Math.max(760, el.clientWidth);
  const height = Math.max(520, el.clientHeight);
  const svg = d3.select(el).append("svg").attr("viewBox", `0 0 ${width} ${height}`);
  const projection = d3.geoMercator().fitSize([width, height], store.geo);
  const path = d3.geoPath(projection);
  const values = features
    .map(f => metricMap.get(String(f.properties?.boro_cd))?.[state.mapMetric])
    .map(Number)
    .filter(Number.isFinite);
  const extent = d3.extent(values.length ? values : [0, 1]);
  const color = d3.scaleSequential(d3.interpolateYlGnBu).domain([extent[0], extent[1] || extent[0] + 1]);

  svg.append("g")
    .selectAll("path")
    .data(features)
    .join("path")
    .attr("d", path)
    .attr("fill", f => {
      const value = +(metricMap.get(String(f.properties?.boro_cd))?.[state.mapMetric]);
      return Number.isFinite(value) ? color(value) : "#ece7dd";
    })
    .attr("stroke", "#fff")
    .attr("stroke-width", 0.8)
    .attr("opacity", f => {
      const boroCd = +(f.properties?.boro_cd || 0);
      return selectedCode && Math.floor(boroCd / 100) !== selectedCode ? 0.22 : 1;
    })
    .on("mousemove", (event, f) => {
      const metric = metricMap.get(String(f.properties?.boro_cd));
      const metricLabel = document.querySelector("#map-metric").selectedOptions[0].textContent;
      showTooltip(event, `<strong>${escapeHtml(f.properties?.label || "Community District")}</strong><br>${metricLabel}: ${oneDecimal(metric?.[state.mapMetric])}<br>Top complaint: ${escapeHtml(metric?.top_complaint || "n/a")}`);
    })
    .on("mouseleave", hideTooltip);

  renderLegend(svg, width, height, color, extent);
}

function communityRows() {
  let rows = store.communityMetrics;
  if (state.borough !== "All") rows = rows.filter(d => d.borough === state.borough);
  return rows.slice().sort((a, b) => d3.descending(+a[state.mapMetric] || 0, +b[state.mapMetric] || 0));
}

function renderLegend(svg, width, height, color, extent) {
  const legendWidth = 220;
  const x = width - legendWidth - 24;
  const y = height - 44;
  const gradientId = "legend-gradient";
  const defs = svg.append("defs");
  const gradient = defs.append("linearGradient").attr("id", gradientId);
  gradient.selectAll("stop")
    .data(d3.range(0, 1.01, 0.1))
    .join("stop")
    .attr("offset", d => `${d * 100}%`)
    .attr("stop-color", d => color(extent[0] + d * ((extent[1] || 1) - extent[0])));

  const g = svg.append("g").attr("class", "legend");
  g.append("rect").attr("x", x).attr("y", y).attr("width", legendWidth).attr("height", 10).attr("fill", `url(#${gradientId})`);
  g.append("text").attr("x", x).attr("y", y + 26).text(oneDecimal(extent[0]));
  g.append("text").attr("x", x + legendWidth).attr("y", y + 26).attr("text-anchor", "end").text(oneDecimal(extent[1]));
}

function renderTime() {
  const records = filteredRecords();
  renderMonthly(records);
  renderHeatmap(records);
}

function renderMonthly(records) {
  const el = document.querySelector("#monthly-chart");
  el.innerHTML = "";
  if (!records.length) {
    emptyChart("#monthly-chart", "No records for this filter.");
    return;
  }
  const rows = rollup(records, "month").sort((a, b) => d3.ascending(a.name, b.name));
  const width = Math.max(420, el.clientWidth);
  const height = Math.max(320, el.clientHeight);
  const margin = { top: 24, right: 26, bottom: 58, left: 64 };
  const innerWidth = width - margin.left - margin.right;
  const innerHeight = height - margin.top - margin.bottom;
  const x = d3.scalePoint().domain(rows.map(d => d.name)).range([0, innerWidth]).padding(0.4);
  const y = d3.scaleLinear().domain([0, d3.max(rows, d => d.requests) || 1]).nice().range([innerHeight, 0]);
  const line = d3.line().x(d => x(d.name)).y(d => y(d.requests)).curve(d3.curveMonotoneX);
  const svg = d3.select(el).append("svg").attr("viewBox", `0 0 ${width} ${height}`);
  const g = svg.append("g").attr("transform", `translate(${margin.left},${margin.top})`);

  g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(5).tickFormat(d3.format("~s")));
  g.append("g")
    .attr("class", "axis")
    .attr("transform", `translate(0,${innerHeight})`)
    .call(d3.axisBottom(x).tickValues(rows.filter((_, i) => i % Math.max(1, Math.ceil(rows.length / 8)) === 0).map(d => d.name)))
    .selectAll("text")
    .attr("transform", "rotate(-30)")
    .style("text-anchor", "end");

  g.append("path").datum(rows).attr("fill", "none").attr("stroke", colors.Status).attr("stroke-width", 3).attr("d", line);
  g.selectAll("circle")
    .data(rows)
    .join("circle")
    .attr("cx", d => x(d.name))
    .attr("cy", d => y(d.requests))
    .attr("r", 4)
    .attr("fill", colors.Status)
    .on("mousemove", (event, d) => showTooltip(event, `<strong>${escapeHtml(d.name)}</strong><br>${number(d.requests)} requests`))
    .on("mouseleave", hideTooltip);
}

function renderHeatmap(records) {
  const el = document.querySelector("#heatmap-chart");
  el.innerHTML = "";
  if (!records.length) {
    emptyChart("#heatmap-chart", "No records for this filter.");
    return;
  }
  const width = Math.max(420, el.clientWidth);
  const height = Math.max(320, el.clientHeight);
  const margin = { top: 24, right: 24, bottom: 40, left: 76 };
  const innerWidth = width - margin.left - margin.right;
  const innerHeight = height - margin.top - margin.bottom;
  const days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
  const hours = d3.range(24);
  const counts = d3.rollup(records, values => values.length, d => d.weekday_name, d => +d.hour);
  const maxValue = d3.max(days.flatMap(day => hours.map(hour => counts.get(day)?.get(hour) || 0))) || 1;
  const x = d3.scaleBand().domain(hours).range([0, innerWidth]).padding(0.04);
  const y = d3.scaleBand().domain(days).range([0, innerHeight]).padding(0.08);
  const color = d3.scaleSequential(d3.interpolateOrRd).domain([0, maxValue]);
  const cells = days.flatMap(day => hours.map(hour => ({ day, hour, requests: counts.get(day)?.get(hour) || 0 })));
  const svg = d3.select(el).append("svg").attr("viewBox", `0 0 ${width} ${height}`);
  const g = svg.append("g").attr("transform", `translate(${margin.left},${margin.top})`);

  g.append("g").attr("class", "axis").call(d3.axisLeft(y).tickSize(0)).call(axis => axis.select(".domain").remove());
  g.append("g").attr("class", "axis").attr("transform", `translate(0,${innerHeight})`).call(d3.axisBottom(x).tickValues([0, 4, 8, 12, 16, 20, 23]));

  g.selectAll("rect")
    .data(cells)
    .join("rect")
    .attr("x", d => x(d.hour))
    .attr("y", d => y(d.day))
    .attr("width", x.bandwidth())
    .attr("height", y.bandwidth())
    .attr("rx", 2)
    .attr("fill", d => d.requests ? color(d.requests) : "#eee9df")
    .on("mousemove", (event, d) => showTooltip(event, `<strong>${escapeHtml(d.day)} ${d.hour}:00</strong><br>${number(d.requests)} requests`))
    .on("mouseleave", hideTooltip);
}

let resizeTimer = null;
window.addEventListener("resize", () => {
  window.clearTimeout(resizeTimer);
  resizeTimer = window.setTimeout(renderActive, 160);
});

init();
