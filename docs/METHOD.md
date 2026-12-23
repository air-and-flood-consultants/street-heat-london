# Method

## 1. The maps

**Ground by day.** Surface temperature from every Landsat 8 and 9 pass over London in June, July and August from 2018 to 2026 with at
least 60% of the window clear: 29 days, at about 11 am GMT, noon by the clock. Scenes with 40% cloud or more over their full area are not
looked at. Cloud, cloud shadow and thin cloud are masked. Each cell is compared with the whole window on the same day, so a cell seen only
on hot days does not come out hotter. The day's level and the cell's difference are settled in turn, four times over. One day, 18 July 2022, is kept out of the map and used as a test. The published grid is 100 m, about
what the satellite's heat sensor can see.

**Warm nights.** Night surface temperature from NASA's Aqua satellite at about 1:30 am, in 1 km pixels: 8-day averages of clear nights,
June to August, 2018 to 2025, each compared with its own average over the window, then smoothed over 1.5 km.

**What the ground is made of.** Tree cover is the share of ground under plants 3 metres or taller, from a 1 m canopy height map. Other
plants are the green that Landsat sees beyond the trees. Buildings and water come from Ordnance Survey, and height above sea level from
its 50 m terrain grid.

**Neighbourhoods.** Census areas (LSOA 2021). Their heat and ground figures are averages over the parts at or beside buildings, so a big
park or field does not hide a hot estate.

## 2. Do the maps hold up?

Correlation is 1 when two maps agree in full and 0 when they have nothing in common. The last column is the share of the hottest tenth of
neighbourhoods that the two have in common; by chance it would be 10%.

| Comparison across 4,994 neighbourhoods | Correlation | Hottest tenth shared |
|---|---|---|
| Day map, made without it, and 18 July 2022 | 0.94 | 68% |
| Days in 2018 to 2021, and days in 2026 | 0.89 | 62% |
| Day map and night map | 0.20 | 7% |
| Day map blurred to 1 km, and night map | 0.22 | 3% |

The last row shows that the gap between day and night does not come from the coarser night pixels. For the first row there is a simpler
rival: ranking neighbourhoods by how built up they are finds 31% of that day's hottest tenth, and by lack of green 24%.

Against air temperature at weather stations. A hot day is one when the six London stations average 27 °C or more. There were 108, and all ten
stations have readings for 92 of them. A hot night is the night after one, and only the 16 nights that all ten stations recorded are used:

| Satellite map | Air temperature | Correlation | Stations |
|---|---|---|---|
| Day | highest on hot days | 0.57 | 6 |
| Day | lowest on hot nights | 0.01 | 6 |
| Night | lowest on hot nights | 0.89 | 10 |
| Night, same six stations | lowest on hot nights | 0.88 | 6 |

With six points, 0.57 could be chance. Ten is not many either, and four of the ten are well outside London.

## 3. What makes the ground hot

The model sees trees, all green cover, buildings, water and height in the 100 m cell, and the first four again as an average over the 500
m around it. Cells more than half water are left out. That leaves 155,694 cells. Each borough is left out in turn, the method is fitted to
the other 32, and the borough is predicted. Error is the mean absolute error in °C.

| Method | Error | Share of variation explained | Worst borough |
|---|---|---|---|
| Average of the other boroughs | 2.10 | none | Bromley, 2.6 |
| Greenness alone (NDVI, straight line) | 1.30 | 57% | City of London, 4.8 |
| Same cover, straight lines | 0.95 | 75% | City of London, 5.4 |
| Boosted trees (XGBoost, used here) | 0.85 | 80% | City of London, 2.4 |

The boosted trees are held to one rule: more trees, more green cover or more water may cool a place but never warm it. We added the rule
after an early version said that planting would warm a few places. It costs a little accuracy: without it the error is 0.82.

How much each input moves the estimate, cell and surroundings together: green cover 47%, trees on top of that 18%, buildings 18%, water
10%, height 7%.

## 4. More trees

We raise tree cover by 10 points, taking hard ground first and then grass, never a roof or water, and ask the model again.

| Ten points more tree cover, average over built-up cells | Boosted trees | Straight lines |
|---|---|---|
| In one 100 m cell only | -0.5 °C | -0.5 °C |
| In every cell around it too | -1.4 °C | -1.1 °C |

Read this with care:

- It compares places. It does not follow a street before and after planting.
- It is the temperature of what the satellite sees, and that includes the treetops themselves. The air cools far less. [A 2024 study of 392
  European urban areas](https://www.pnnl.gov/publications/daytime-cooling-efficiencies-urban-trees-derived-land-surface-temperature-are-much)
  puts ten points more tree cover at about 0.75 °C seen from a satellite and about 0.06 °C in the air, on average by day.
- Our 1.1 to 1.4 °C is higher than that study's satellite figure. London on clear summer days near noon is not the same as a European
  average, but we have not tested why they differ.
- The two columns are two models, not the ends of an uncertainty range.
- For full replacement, [a study of 293 European cities](https://pmc.ncbi.nlm.nih.gov/articles/PMC8611034/) finds urban trees 8 to 12 °C
  cooler than dense built-up ground in Central Europe. Our straight lines give about 11 °C from no trees and no green to all trees.

## 5. Which neighbourhoods come first

Six measures, each turned into a rank among London's neighbourhoods:

| Measure | From |
|---|---|
| Hot ground by day | Landsat |
| Warm nights | Aqua |
| Age: over 65 and under 5 | Census 2021 |
| Poor health: bad or very bad | Census 2021 |
| Low income | English Indices of Deprivation 2025 |
| Homes: flats, and too few bedrooms, in equal parts | Census 2021 |

We draw 5,000 sets of weights. Every mix is equally likely, except that the two heat measures together must get at least a third. For each
set we add up the ranks and mark the top tenth, 499 neighbourhoods. A neighbourhood is **firm** when it is marked for at least 90% of the
sets.

| | Neighbourhoods |
|---|---|
| Firm | 65 |
| Depends on the weights: more than 2% and under 90% | 1,621 |
| Rarely or never: 2% or less | 3,308 |

How far this rests on our choices:

- If heat must get between a third and two thirds, 64 of the 65 stay firm.
- If heat may get any weight, down to none, 29 stay firm.
- Another 5,000 random sets move no neighbourhood by more than 3 points.
- The measures overlap. Low income, poor health and crowded homes go together, so places that do badly on all three have a head start.

**Leaving out a measure** changes the list a good deal, because the six are our choice. When one of the two heat measures is left out, the
other must still get at least a third of the weight:

| Without | Firm | Of the original 65 |
|---|---|---|
| Hot ground by day | 194 | 42 |
| Warm nights | 165 | 35 |
| Age | 94 | 54 |
| Poor health | 46 | 36 |
| Low income | 40 | 38 |
| Homes | 59 | 35 |

**The bar** is our choice too. At 80% of the sets instead of 90%, 120 neighbourhoods are firm. At 95%, 32 are.

## 6. What we tried and dropped

These are in `results/variants.json`, written by `scripts/compare_models.py`.


- **How much sunlight the ground reflects.** Error 0.82 instead of 0.85. We left it out because a planner cannot read it off a plan.
- **A wider ring of 1.1 km.** Error 0.83 instead of 0.85. Not worth four more inputs.
