# Urban Pulse Final Report

## Executive Summary

Urban Pulse analyzes NYC 311 service requests as a civic nervous system: residents report problems, agencies receive them, complaint types reveal neighborhood stress, and statuses show whether requests are closed or still moving through the system.

This run used data collected from the live NYC Open Data API or a cached live extract.

The current run analyzes **50,000 requests** from **2024-01-31** to **2026-05-24**. The leading complaint type is **Noise - Residential** with **11,331 requests**. The busiest agency is **NYPD**, and the busiest borough in the sample is **Brooklyn**.

## Research Questions

1. Which neighborhoods experience similar types of 311 complaints?
2. Which agencies receive the heaviest complaint flows?
3. Which complaint types form broader civic categories?
4. How do complaint patterns change by month, weekday, and hour?
5. Which community districts have high complaint rates after normalizing by population?

## Data Sources

- NYC 311 Service Requests from 2020 to Present: https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2010-to-Present/erm2-nwe9/about_data
- NYC Community District Boundaries: https://data.cityofnewyork.us/City-Government/Community-Districts/5crt-au7u
- NYC Population by Community District: https://data.cityofnewyork.us/City-Government/New-York-City-Population-By-Community-Districts/xi7c-iiu2
- D3 Sankey reference: https://d3-graph-gallery.com/sankey
- D3 interactive chord/network reference: https://d3-graph-gallery.com/graph/chord_interactive.html

The 311 source page reports a large live dataset; this project uses a sampled and cleaned subset for browser performance. The pipeline keeps the sample reproducible and stores dashboard-ready aggregate files.

## Methods

The project pipeline performs six main steps:

1. Collect a stratified monthly sample of 311 records from the Socrata API.
2. Clean date, borough, agency, complaint, status, community board, and coordinate fields.
3. Parse community board labels into BoroCD identifiers.
4. Add complaint categories using rule-based text classification.
5. Aggregate data for Sankey, network, temporal, and community district views.
6. Export compact JSON files and SVG figures for the D3 dashboard and report.

The dashboard uses D3 for the Sankey flow, force-directed network, map, ranked bars, monthly trend, and hour-by-weekday heatmap.

## Findings

### Complaint Types

- Noise - Residential: 11,331 requests
- Illegal Parking: 7,997 requests
- Noise - Street/Sidewalk: 4,979 requests
- HEAT/HOT WATER: 3,655 requests
- Blocked Driveway: 2,880 requests
- Noise - Commercial: 2,405 requests
- Noise - Vehicle: 1,057 requests
- UNSANITARY CONDITION: 999 requests
- Noise: 947 requests
- Street Condition: 714 requests

![Top complaint types](figures/top_complaints.svg)

### Agency Workload

- NYPD: 33,173 requests, median response 1.1 hours, top complaint Noise - Residential
- HPD: 7,169 requests, median response 65.6 hours, top complaint HEAT/HOT WATER
- DEP: 2,058 requests, median response 22.7 hours, top complaint Noise
- DOT: 1,995 requests, median response 33.9 hours, top complaint Street Condition
- DSNY: 1,965 requests, median response 31.7 hours, top complaint Dirty Condition
- DOHMH: 914 requests, median response 32.7 hours, top complaint Rodent
- DPR: 751 requests, median response 158.6 hours, top complaint Damaged Tree
- DOB: 736 requests, median response 313.6 hours, top complaint General Construction/Plumbing

The Sankey view is useful because it shows how borough-level demand flows into agencies and then into complaint types. This is more informative than a simple bar chart because it shows the structure of the civic response system.

### Borough Pattern

- Brooklyn: 14,734 requests
- Queens: 12,227 requests
- Bronx: 10,994 requests
- Manhattan: 10,267 requests
- Staten Island: 1,740 requests
- Unspecified: 38 requests

![Borough request volume](figures/borough_requests.svg)

### Community District Rate

The highest normalized complaint-rate community districts in this run are:

- BX 12 (Bronx): 2,330 requests, 152.9 per 10,000 residents, top complaint: Noise - Residential
- MN 05 (Manhattan): 659 requests, 127.5 per 10,000 residents, top complaint: Noise - Commercial
- BK 02 (Brooklyn): 1,142 requests, 114.6 per 10,000 residents, top complaint: Illegal Parking
- MN 10 (Manhattan): 1,153 requests, 99.6 per 10,000 residents, top complaint: Noise - Residential
- MN 09 (Manhattan): 1,059 requests, 96.1 per 10,000 residents, top complaint: Noise - Street/Sidewalk

Rate normalization matters because a high raw complaint count may simply reflect a large residential population. Complaint rate per 10,000 residents makes cross-district comparison more meaningful.

### Time Pattern

The busiest weekday is **Saturday**, and the busiest hour is **22:00**.

![Monthly request trend](figures/monthly_requests.svg)

## Visualization Design

The project uses multiple visual encodings:

- Sankey width encodes request volume across borough, agency, complaint type, and status.
- Network node size encodes weighted degree and node importance.
- Map color encodes request rate or volume by community district.
- Heatmap color encodes request density by weekday and hour.
- Ranked bars support quick comparison of top agencies and complaint types.

## Limitations

311 data measures reported problems, not all real problems. Reporting behavior differs across neighborhoods, language communities, income levels, housing types, and access to digital tools. The sample also reflects the selected time window and API limit. A final research-grade version should run the pipeline over a larger full-year or multi-year extract.

## Next Steps

- Expand the pipeline to a full multi-year extract using chunked Socrata queries.
- Add census demographic indicators for socioeconomic comparison.
- Add clustering or embeddings for complaint descriptions.
- Add model-based anomaly detection for sudden complaint spikes.
- Compare request creation time with closure time by agency and complaint type.
