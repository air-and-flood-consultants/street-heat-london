# Data, licences and attribution

The code is Apache 2.0. The tables in `data/` are derived from the open data below and are published under the same terms as their
sources, which allow commercial use with attribution. None needs an account or a key.

| Data | Publisher | Licence | Used for |
|---|---|---|---|
| [Landsat 8 and 9, Collection 2 Level 2](https://planetarycomputer.microsoft.com/dataset/landsat-c2-l2), summers 2018 to 2026 | US Geological Survey | [No restrictions](https://registry.opendata.aws/usgs-landsat/) | ground by day, green cover |
| [MODIS Aqua MYD11A2 version 6.1](https://planetarycomputer.microsoft.com/dataset/modis-11A2-061), summers 2018 to 2025 | NASA | [No restrictions](https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MYD11A2#terms-of-use) on use, sale or redistribution | warm nights |
| [High Resolution Canopy Height Maps, version 1](https://registry.opendata.aws/dataforgood-fb-forests/) | Meta and World Resources Institute, 2024 | [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/) | tree cover. We counted pixels of 3 m or taller in each cell |
| [OS OpenMap Local](https://www.ordnancesurvey.co.uk/products/os-open-map-local), [OS Terrain 50](https://www.ordnancesurvey.co.uk/products/os-terrain-50), [Code-Point Open](https://www.ordnancesurvey.co.uk/products/code-point-open) | Ordnance Survey | Open Government Licence v3.0 | buildings, water, height, postcodes |
| [Census 2021](https://www.nomisweb.co.uk/sources/census_2021_bulk) tables TS007A, TS037, TS044 and TS052, and LSOA boundaries | Office for National Statistics | Open Government Licence v3.0 | people, age, health, homes |
| [English Indices of Deprivation 2025](https://www.gov.uk/government/collections/english-indices-of-deprivation), file 7 | Ministry of Housing, Communities and Local Government | Open Government Licence v3.0 | low income |
| [Integrated Surface Data Lite](https://registry.opendata.aws/noaa-isd/), 2018 to 2025 | US National Oceanic and Atmospheric Administration | [Open to the public](https://registry.opendata.aws/noaa-isd/) | testing against air temperature at ten stations. Not republished here |

Attribution to keep if you reuse the tables:

> Landsat images courtesy of the US Geological Survey. MODIS data from NASA. High Resolution Canopy Height Maps (CHM), Meta and World
> Resources Institute, 2024, CC BY 4.0, source imagery © 2016 Maxar. Source: Office for National Statistics licensed under the Open
> Government Licence v3.0. Contains OS data © Crown copyright and database right 2026. Contains Royal Mail data © Royal Mail copyright
> and database right 2026. Contains National Statistics data © Crown copyright and database right 2026. Contains public sector information
> licensed under the Open Government Licence v3.0.

The canopy map is described in Tolan and others, 2024, *Very high resolution canopy height maps from RGB imagery*, Remote Sensing of
Environment 300, 113888.

The demo page draws its background from OpenStreetMap tiles, © OpenStreetMap contributors. No OpenStreetMap data is in the tables or the
results.

## Where the build script looks for the downloads

```
heat/landsat/                 written by scripts/fetch_landsat.py
heat/canopy.npz, plants.npz, nights.npz, lsoa.geojson, stations/   written by scripts/fetch_layers.py
heat/osm_local/opmplc_tq.zip and opmplc_tl.zip   OS OpenMap Local, shapefile version, squares TQ and TL
os/terrain50.zip              OS Terrain 50, ASCII grid version
os/codepo_gb.zip              Code-Point Open, CSV version
ons/ts007a.zip, ts037.zip, ts044.zip, ts052.zip   Census 2021 bulk files
ons/iod2025_file7.csv         English Indices of Deprivation 2025, "File 7: all ranks, scores, deciles and population denominators"
```
