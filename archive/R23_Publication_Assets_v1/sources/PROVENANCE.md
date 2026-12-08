# Source and parameter register

Review date: 7 December 2026. Local source evidence and external guidance are distinguished below.

## UTP (historical W1–W3 and stress)

Evidence: C2_UGV_Reproducibility_Deposit_v1_REVIEW.zip, C2_reproducibility_v1/campaigns/W2/inputs/source_manifest.json and nominal/{utp_graph.graphml,hotspot_locations.csv,app.py,flexible_depot_policy.py,charging_port_allocator.py}. All five byte fingerprints match the source manifest. The saved graph has 474 nodes and 1,237 directed edges; metadata records OSMnx 2.1.0, simplified=True, EPSG:4326 and creation time 2026-07-24 20:27:52 (timezone unspecified). This is a file creation timestamp, not a verified historical OSM snapshot date. The historical app's load_graph explicitly converts directed inputs to undirected routing. The archived input graph count is not the runtime edge count.

The original hotspot CSV contains 87 rows, including one blank-weight row, 86 positive-weight rows and 73 positive-weight nodes. Total positive weight is 173. Categories and weights are model inputs; neither observed passenger demand nor empirical trip counts are established by the CSV. Original acquisition query, boundary, original feature source, manual edits, weight assignment record and generation script were not recovered from the inspected archives. OSMnx metadata supports an OSM origin for the road graph but does not establish the rights or lineage of every hotspot. Verify original sources before public redistribution.

## UM (W4)

Evidence: UGV_W4_Network_Inputs_v1.zip, w4_network_input_staging_v1/; 8 manifest-linked file hashes independently match. Boundary: OSM relation 4046604, Nominatim lookup recorded in boundary_manifest.json, retrieved 2026-11-22T05:16:49.505269+00:00. Original road and feature manifests request snapshot 2026-11-01T00:00:00Z. Cached Overpass responses (10,291 road-query elements; 16,012 feature-query elements) carry OSM/ODbL notices. Their osm_base timestamps are 2026-11-22T05:17:56Z and 2026-11-22T05:21:01Z, respectively; these service timestamps do not establish or refute the requested historical query date. Exact original query text is not verified. Report requested snapshot separately from retrieval and graph creation. The saved directed retained graph has 331 nodes and 717 edges, OSMnx 2.1.1; manifest records drive_service and 1,084 extracted features. UM is an OSM-derived database; preserved source bytes and remapping evidence are in the prior packages. R18.8/R18.9 and R18.20 document the later hotspot remapping and directional integration; use final scenario CSVs rather than the original derived CSVs for rerunning W4. No physical access or field demand validation is established. Different graph direction handling and site selection mean network comparisons are transportability comparisons, not isolated causal geography effects.

## Energy inputs

Evidence: C2 W1/SOURCE_DECISION.md and W1/energy_model.py. Four frozen combinations: E0 50 W travel/dwell and 1500 W DC charger bus; E1 292.8 W travel/dwell and 1500 W bus; E2 50 W travel/dwell and 1130 W bus; E3 292.8 W travel/dwell and 1130 W bus. Parked load 50 W, capacity 9000 Wh, reserve fraction 0.2, charger efficiency 0.9, battery charge efficiency 0.85, taper onset SOC 0.8 and end fraction 0.1 retained. W2/W4 use E0. Parameters are assumptions, not calibrated UGV measurements.

- Brown et al., Development of an Energy Efficient and Cost Effective Autonomous Vehicle Research Platform, Sensors 22 (2022), 5999, https://doi.org/10.3390/s22165999. ORNL publication record https://impact.ornl.gov/en/publications/development-of-an-energy-efficient-and-cost-effective-autonomous-/ confirms 242.8 W typical additional power for their platform. W1 uses it as incremental active-duty sensitivity, not complete UGV measured power. Added to 50 W baseline.
- Leng et al., Profiling Power Consumption in Low-Speed Autonomous Guided Vehicles, IEEE RA-L 9(7), 6027–6034 (2024), https://doi.org/10.1109/LRA.2024.3396051. Bibliographic details checked; presimulation source decision documents prior full-text review. Supports distinction between propulsion and autonomy loads, not transfer of specific calibrated power. No licensed paper PDF included.
- Rentech, Golf Cart Battery Solutions, 4-EVF-150, manufacturer brochure https://rentechsolutions.co.za/wp-content/uploads/2020/09/Rentech-LA-Golf-Cart-Batteries.pdf, pp. 1–2. Extracted text confirms 8 V, 150 Ah at 3-hour rate and first charging stage 0.12–0.15 of rated capacity in amperes. Screenshot retrieval failed; extracted text was checked, not independently visually verified this turn. Lower-bound analogue: 0.12 × 150 = 18 A; nominal 60 V assumed pack gives 1080 W before storage efficiency, plus 50 W parked load gives 1130 W charger DC bus. Not a specified physical 60 V pack of 8 V blocks; actual chemistry, BMS, voltage and charger curves remain unknown. Net stored bulk energy rate is (1130−50)×0.85 = 918 Wh/h, not 1080 Wh/h. No source PDF redistributed.

## Licence sources checked

- OpenStreetMap copyright: https://www.openstreetmap.org/copyright — ODbL attribution and sharing of modified databases.
- OSMF attribution guidelines: https://osmfoundation.org/wiki/Licence/Attribution_Guidelines — attribution accompanying databases and printed maps.
- ODbL 1.0 full terms: https://opendatacommons.org/licenses/odbl/1-0/ — derivative database and produced-work requirements, especially sections 4.3–4.6.
- OSMnx project docs: https://osmnx.readthedocs.io/en/stable/ — MIT for software; distinct from OSM data rights. No third-party software binaries bundled for this R21 supplement.

The upstream open-data license is identified for UM; compliance of the eventual public release is not yet verified. Other source-code ownership and dependency redistribution permissions are not assigned by this report.
