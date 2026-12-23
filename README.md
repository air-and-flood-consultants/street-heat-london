# street-heat-london

**Where is London's ground hottest by day, where does it stay warm at night, and which neighbourhoods come first under nearly every
weighting we tried?**

A heat risk map usually adds up heat, age, health and income with weights that somebody picked. Pick others and the list changes. This
tool tries 5,000 sets of weights and tells you which neighbourhoods come out on top nearly every time. It covers all 4,994 London
neighbourhoods (census areas of about 1,700 people).

- A **council climate or public health officer** asks which neighbourhoods to put first, and how safe that choice is.
- An **urban designer or landscape architect** asks what the ground is made of at a spot, and how places with more trees compare.
- A **community group** types in a postcode.

[Open the demo map](https://air-and-flood-consultants.github.io/street-heat-london/) · [Method](docs/METHOD.md) ·
[Data and licences](DATA-LICENCES.md)

## What we found

- **65 neighbourhoods, home to about 120,000 people, are firm priorities.** They are in London's top tenth for at least nine in ten sets
  of weights, when heat always counts for at least a third. 21 of them are in Newham and 10 in Southwark.
- **A single score is shakier than it looks.** Count everything equally and you get a list of 499. For 163 of the 499, most other weights
  drop them from the list.
- **Hot by day and warm at night are different places.** Only 7% of the neighbourhoods with the hottest tenth of ground by day are also in
  the warmest tenth at night. By day the east is hottest: Barking and Dagenham, Redbridge and Newham. At night it is the centre:
  Westminster, Kensington and Chelsea, and Lambeth.
- **The daytime picture says little about hot nights.** At weather stations, the night map follows how warm the air stays on hot nights
  (correlation 0.89, ten stations). We found no such link for the daytime map (correlation 0.01), though six stations cannot rule one out.
  Warm nights matter for health, so a daytime satellite map alone can send help to the wrong place.
- **The map holds up on a day it has not seen.** Made without 18 July 2022, the clear day before London first passed 40 °C, it still finds
  68% of that day's hottest tenth. How built up a place is finds 31%, and lack of green 24%.
- **What the ground is made of explains most of the daytime heat.** We left out each borough in turn and predicted it from the others:

| Method | Typical error, °C | Worst borough, °C |
|---|---|---|
| Average of the other boroughs | 2.10 | 2.6 |
| Greenness alone | 1.30 | 4.8 |
| Trees, green cover, buildings, water and height, with straight lines | 0.95 | 5.4 |
| **The same, with boosted trees (used here)** | **0.85** | **2.4** |

- **Machine learning helped here, mostly where London is unusual.** The gain is small on average and large in the City of London.
- **Trees go with cooler ground.** Our two models put the ground about 1.1 to 1.4 °C cooler by day where trees cover ten more points of what
  is now mostly roads and yards, here and all around, with buildings and water unchanged. That is the surface seen from above, which
  includes the cool treetops themselves. The air cools far less.

## Use it

Not a programmer? The [demo map](https://air-and-flood-consultants.github.io/street-heat-london/) needs nothing installed. The rest is for
whoever looks after your data. You need [Python](https://www.python.org/downloads/) 3.10 or later and
[Git](https://git-scm.com/downloads). Type the commands into a terminal (Terminal on a Mac, PowerShell on Windows).

```bash
pip install git+https://github.com/air-and-flood-consultants/street-heat-london
```

**One neighbourhood**, by postcode, or by census code or name:

```bash
street-heat area E13 8JH
```

**Which neighbourhoods should this borough put first?**

```bash
street-heat borough Newham --top 10
```

**What is at this spot, and how do similar places with more trees compare?** Give easting and northing, or latitude and longitude. `--trees 20` means 20 points
more tree cover, for example from 8% to 28% of the ground:

```bash
street-heat place 51.5267 0.0247 --trees 20
```

Add `--json` to get every number.

### With an AI assistant

The same three questions are available to Claude, ChatGPT and other assistants that can use tools through the Model Context Protocol
(MCP), the common way to plug a program into an assistant:

```bash
pip install "street-heat-london[mcp] @ git+https://github.com/air-and-flood-consultants/street-heat-london"
```

Then add a local server that runs the command `street-heat-mcp`.

## What is new here

London has good heat maps already: the Greater London Authority's satellite hot spots and Climate Risk Map, and Ordnance Survey's heat
vulnerability work among them. We did not find an open tool that:

1. says how firm each neighbourhood's place in the queue is, instead of giving one score with one set of weights;
2. puts day and night side by side and checks both against air temperature at weather stations;
3. publishes the test on a day and on boroughs the model has not seen, next to the simpler methods.

If you know of one, please open an issue and we will link to it.

## Limits

- **Ground, not air.** The day map is the temperature of the ground, roofs and treetops from above, at about noon. It is not the air people breathe,
  and not the temperature inside a home.
- **A morning picture may flatter tall districts.** The City looks cool by day. We think that is partly shade from tall buildings, and
  heavy buildings that have not warmed up yet. We have not tested it.
- **The night map is coarse.** Its pixels are 1 km wide and we smooth them, so it cannot tell one street from the next.
- **Few weather stations.** Ten for the night check and six for the day check, several of them at airports. Take the correlations as a
  sign, not proof.
- **The tree figure is a link, not a promise.** It compares places with more and fewer trees. New trees take decades to grow, and the tool
  caps the planting at the ground that is not already a roof or water.
- **Tree cover comes from images taken from 2016 to 2019.** Trees planted or felled since are missing.
- **The six measures are our choice, and the list depends on them.** Leave one out and between 35 and 54 of the 65 stay firm. Heat always
  gets at least a third of the weight, even when one of its two measures is the one left out. If heat may get any weight at all, 29 of the 65 stay firm. Treat the list as a place to
  start looking.
- **It leaves things out**: air conditioning, how well homes are insulated, how close cool spaces are, and who lives alone.
- Census figures are from 2021. This is a first look. It is not a heat risk assessment.

## Rebuild it

`data/` holds the small tables the tool needs. To rebuild them, download the files in [DATA-LICENCES.md](DATA-LICENCES.md), then run these
in order.

```bash
git clone https://github.com/air-and-flood-consultants/street-heat-london
```
```bash
cd street-heat-london
```
```bash
pip install -e ".[build,mcp,test]"
```
```bash
python scripts/fetch_landsat.py --out <folder>/heat/landsat
```
```bash
python scripts/fetch_layers.py canopy --out <folder>/heat
```
```bash
python scripts/fetch_layers.py plants --out <folder>/heat
```
```bash
python scripts/fetch_layers.py nights --out <folder>/heat
```
```bash
python scripts/fetch_layers.py places --out <folder>/heat
```
```bash
python scripts/fetch_layers.py stations --out <folder>/heat
```
```bash
python scripts/build_data.py --raw <folder>
```
```bash
python scripts/evaluate.py
```
```bash
pytest
```

## Licence

Code: Apache 2.0. Data: see [DATA-LICENCES.md](DATA-LICENCES.md). Made by [Air & Flood
Consultants](https://www.airandfloodconsultants.co.uk).
