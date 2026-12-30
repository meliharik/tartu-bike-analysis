# Tartu by city bike

[![City bike 2240 at its stand in Tartu after rain](docs/cover.jpg)](https://meliharik.github.io/tartu-bike-analysis/)

Every ride of July 2019, the first full month of Tartu's bike share, and 11,921 of them followed street by street.

**[Open the page](https://meliharik.github.io/tartu-bike-analysis/)** or read [all findings with the numbers behind them](FINDINGS.md).

This project belongs to [Nordic bikes](https://github.com/meliharik/nordic-bikes), next to [Norway](https://github.com/meliharik/norway-bike-analysis) and [Helsinki](https://github.com/meliharik/helsinki-bike-analysis).

## Some of what came out

* **137,047 rides in 31 days.** Each bike went out seven times a day. Trondheim, a city twice the size, needed all of 2023 for a similar number.
* **More than a third of the rides were for the ride.** 37 percent took far longer than the way needed, twice as many as in Oslo, Bergen, Trondheim or Helsinki. It was not the free trial.
* **The motor cancels the hill.** On a regular bike a two percent slope costs 23 percent more time than the way down, likely 16 to 40. On an electric bike it is 1 percent, likely −5 to 8, and the bikes do not pile up at the bottom.
* **The evening city.** Only 31 percent of the workday rides started in rush hour, 40 percent after six in the evening.
* **Riders pay ten percent extra for a calmer street.** A metre beside heavy traffic feels like 1.8 metres, a metre on a cycle path like 0.7.
* **One night there was a stand called Metallica.** 178 bikes came to the concert of 18 July.

## Can a machine ride like the people of Tartu?

Learned on 18, 19 and 25 July, tested on 3,065 rides of 26 July.

| Given start and end | Share of the real path covered |
| --- | ---: |
| Shortest path | 54% |
| Path by street taste | 55% |
| Turn by turn model | 55% |
| Another rider between the same two stands | 55% |
| Streets others used | 59% |
| Learned choice among ten paths | 60% |
| Best of its three favourites | 68% |

At a single junction the model picks the right way out in 87 percent of the cases. When the end is hidden, the first guess for the destination is right for 8 percent of the rides at the start, 29 percent halfway and 63 percent after four fifths of the way.

## Forecasting the stands

My master's thesis asks whether knowing the streets helps to forecast how many bikes will leave each stand of Tartu. With one month of data no trained model beats a plain rule yet: what a stand usually does at this hour explains 56 percent of the change, the best network 55. A network that learned in Oslo, Bergen, Trondheim and Helsinki and never trained on a ride in Tartu reaches 59. The whole experiment on five cities has [its own page](https://meliharik.github.io/nordic-bikes/thesis/), in plain words and in technical ones.

## What is in here

| Folder | Content |
| --- | --- |
| `data/` | The files of the city: one workbook with the whole month, GPS points and rides of four days |
| `analysis/` | What only Tartu needs: cleaning the workbook, matching GPS to streets, route prediction, the data of the page |
| `docs/` | The page, served by GitHub Pages, with the table behind every chart in `docs/data` |
| `results/` | Every number of the study as JSON |
| `FINDINGS.md` | Everything that was found, in words, and the numbers behind it |
| `run.sh` | From the raw files to the page |

Everything that works for any city is in the Python package [`bikelab`](https://github.com/meliharik/nordic-bikes/tree/main/bikelab), which all projects share.

## Run it yourself

```bash
./run.sh
```

The raw files are in this repository, the street map and the weather come with the package. Plan for Python 3.11 and Node 22 or newer, 4 GB of memory and two to three hours, most of them for the route models.

## What is new in this version

* The whole month instead of four days. The workbook in `data/` holds all 170,023 records of July, so weekdays and weekends can finally be compared.
* GPS tracks are matched to the street network. Before, they were points on a heat map.
* Every prediction is tested on a day the model has never seen, next to simple rules it has to beat.
* The grouping of users is gone. The data numbers the bikes, not the people.

The first version is kept on the branch [`v1-2025`](https://github.com/meliharik/tartu-bike-analysis/tree/v1-2025).

## Data

| Source | What | Licence |
| --- | --- | --- |
| [Tartu City Government](https://andmed.eesti.ee/datasets/tartu-linnavalitsuse-andmekogud-rattaringlus) | Rides of July 2019, GPS points of 18, 19, 25 and 26 July | CC BY-SA 3.0 |
| [Open Meteo](https://open-meteo.com) | Hourly weather | CC BY 4.0 |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | Streets, places, buildings, water | ODbL |

The data has no information about riders. It covers one month in the middle of the holidays, so it shows how a new system starts, not an ordinary year.

The code is under the MIT licence. The numbers and drawings made from the rides keep the licence of the data, CC BY-SA 3.0. The photos on the page have [their own authors and licences](https://github.com/meliharik/nordic-bikes/blob/main/site/photos/README.md), listed one by one.
