Author Orgest Zenelaj


# Urban Pulse: NYC 311 Complaint Ecosystem


Urban Pulse is a full data science and visualization project built around NYC 311 service requests. It combines data collection, cleaning, temporal analysis, spatial aggregation, graph modeling, and an interactive D3 dashboard.

## Project Question

How do everyday urban problems move through New York City's civic response system, and which neighborhoods share similar complaint patterns?

## What This Project Includes

- A reproducible Python data pipeline in `src/process_data.py`
- Public data collection from NYC Open Data Socrata APIs
- A final report in `reports/final_report.md`
- SVG report figures in `reports/figures/`
- A D3 dashboard in `dashboard/index.html`
- Sankey flow analysis: borough -> agency -> complaint type -> status
- Network analysis of neighborhood and complaint-type relationships
- Temporal analysis by month, weekday, and hour
- Community district complaint-rate analysis

## Data Sources

- NYC 311 Service Requests from 2020 to Present: <https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2010-to-Present/erm2-nwe9/about_data>
- NYC Community District Boundaries: <https://data.cityofnewyork.us/City-Government/Community-Districts/5crt-au7u>
- NYC Population by Community District: <https://data.cityofnewyork.us/City-Government/New-York-City-Population-By-Community-Districts/xi7c-iiu2>
- D3 Sankey reference: <https://d3-graph-gallery.com/sankey>
- D3 interactive chord/network reference: <https://d3-graph-gallery.com/graph/chord_interactive.html>

## Run the Project

From this folder:

```powershell
.\run_project.ps1
```

Or run the pieces manually:

```powershell
python -m pip install -r requirements.txt
python src/process_data.py --limit 50000 --refresh
python -m http.server 8765 -d dashboard
```

Then open:

<http://localhost:8765>

## Notes

The pipeline is designed to use live NYC Open Data. If the API cannot be reached, it will reuse an existing cached raw extract when one is available.

If your computer uses `python3` instead of `python`, replace `python` with `python3` in the commands above.
