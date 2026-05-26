Author Orgest Zenelaj

# Project Proposal: Urban Pulse

## Overview

**Title:** Urban Pulse: Mapping NYC's 311 Complaint Ecosystem Through Networks, Flows, and Neighborhood Stress

**Objective:** This project analyzes NYC 311 service requests to understand how urban problems cluster across neighborhoods, agencies, complaint types, and time. The final visualization shows not just where complaints happen, but how different civic issues are connected, which neighborhoods share similar complaint patterns, and which city agencies handle the largest flows of problems.

**Importance:** This topic matters because 311 data reflects everyday problems people experience: noise, housing issues, rodents, sanitation, blocked streets, heat complaints, illegal parking, and public safety concerns. The project connects data science to real neighborhood quality-of-life issues and can reveal patterns that simple bar charts or maps would miss.

## Prior Work

The main visualization inspiration comes from the D3 Graph Gallery's Sankey diagram and interactive chord/network examples.

The D3 Sankey Gallery shows how Sankey diagrams represent flow using nodes and links. This project adapts that idea to show how requests move from boroughs to city agencies, complaint types, and final statuses.

- D3 Sankey Gallery: <https://d3-graph-gallery.com/sankey>
- D3 Interactive Chord Diagram: <https://d3-graph-gallery.com/graph/chord_interactive.html>

This project extends the base examples by combining D3 Sankey flows, network-style relationship analysis, community district rates, temporal heatmaps, and an analytical report.

## Data

### Primary Dataset

**NYC 311 Service Requests from 2020 to Present**  
URL: <https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2010-to-Present/erm2-nwe9/about_data>

Each row represents a service request. Key fields include unique key, created date, closed date, agency, agency name, complaint type, descriptor, status, borough, community board, ZIP code, latitude, longitude, channel type, and resolution description.

### Geographic Dataset

**NYC Community District Boundaries**  
URL: <https://data.cityofnewyork.us/City-Government/Community-Districts/5crt-au7u>

This dataset provides community district geometry for maps and spatial aggregation.

### Population Dataset

**New York City Population by Community District**  
URL: <https://data.cityofnewyork.us/City-Government/New-York-City-Population-By-Community-Districts/xi7c-iiu2>

This dataset is used to normalize complaint volume into complaint rates per 10,000 residents.

## Data Volume

The live 311 source contains millions of records. The project pipeline samples up to 50,000 recent service requests by default for reproducible local analysis. The dashboard uses aggregated and compact records so it remains responsive in a browser.

## Data Richness

The data includes temporal, categorical, geographic, administrative, and status fields. This supports:

- Time series analysis
- Choropleth and community district analysis
- Sankey flow visualization
- Complaint-type clustering
- Agency workload analysis
- Network analysis of neighborhoods and complaint patterns

## Planned Libraries

The runnable local core uses Python, pandas, numpy, standard library APIs, and D3.js. The full extension plan also supports NetworkX, GeoPandas, DuckDB, Plotly, Altair, and scikit-learn if installed.

## Final Product

The final project includes:

- A reproducible data pipeline
- A written report
- Analysis figures
- An interactive D3 dashboard
- A Sankey flow model
- A graph/network model
- A temporal heatmap
- Community district complaint-rate analysis
