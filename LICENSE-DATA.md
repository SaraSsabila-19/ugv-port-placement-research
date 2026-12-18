# Licences for data, results and documentation

The repository combines code and data under different terms. `provenance/FILE_PROVENANCE.csv` gives the licence of every file in its `licence` column.

| Material | Licence |
|---|---|
| Code: `simulator/`, `analysis/`, `verification/`, `provenance/build/`, and every other `.py` file | MIT (`LICENSE`) |
| Data, results, tables, figures, experiment records and documentation not listed below | Creative Commons Attribution 4.0 International (CC BY 4.0), https://creativecommons.org/licenses/by/4.0/ |
| Road graphs, UM hotspot files and the UM acquisition archive derived from OpenStreetMap (`data/networks/UTP_road_graph.graphml`, `data/networks/UM_road_graph.graphml`, `data/networks/UTP_source_manifest.json`, `data/networks/hotspots/UM_*.csv`, `data/networks/UM_network_inputs.zip`) | Open Database License 1.0 (ODbL), https://opendatacommons.org/licenses/odbl/1-0/ |
| Values derived from the ESOGU-ML5EV dataset (`data/external_derived/W6_02_EXTERNAL_ENERGY_PER_TRIP.csv`, `results/external/W6_02_EXTERNAL_ENERGY_ASSESSMENT.json`) | CC BY 4.0 for this work; the source dataset is under the Apache License 2.0 |

Copyright © 2026 Saraban Salsabila for all material produced in this study.

## Attribution

Map data © OpenStreetMap contributors, available under the Open Database License. https://www.openstreetmap.org/copyright

Any database derived from the ODbL files above must be distributed under the ODbL. Figures and tables that show map data must carry the attribution above and state that the data are available under the ODbL.

ESOGU-ML5EV dataset, version 1.0.0, Zenodo, https://doi.org/10.5281/zenodo.14912892, Apache License 2.0. Its authors ask users to cite: A. A. Polat, S. Bozkurt Keser, İ. Sarıçiçek, A. K. Erdoğmuş, A. Kafalı, A. Yazıcı, A dataset for state of charge and range estimation of an L5 type electric vehicle that is used for urban logistic, Data in Brief 62 (2025) 111933.

RealLabHH emoin booking records (E. Neidhardt, A. Sauerländer-Biebl, Zenodo, https://doi.org/10.5281/zenodo.14831830) were used only through aggregate counts (`data/external_derived/W6_03_DEMAND_HALFHOUR.csv`, `results/external/W6_03_DEMAND_BENCHMARK.json`). The source records are not redistributed here; obtain them from the original record under its own terms.
