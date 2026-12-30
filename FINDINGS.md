# Tartu by city bike: all findings

Every ride of July 2019, the first full month of Tartu's bike share, and 11,921 of them followed street by street.

This is the long version of [the page](https://meliharik.github.io/tartu-bike-analysis/). `report/findings.py` in [nordic-bikes](https://github.com/meliharik/nordic-bikes) writes it from the result files, so its numbers always match them.

## One month here, one year there

Riders made 137,047 rides in July 2019. The bikes of Trondheim, a city twice the size, needed all of 2023 for 136,467.

Each bike went out 7.3 times a day. Two in three rides used the free trial that came with the launch.

### No morning rush to speak of

In Oslo or Bergen the week stands on two legs, eight in the morning and four in the afternoon. In Tartu's first July the morning is a small step and the day climbs until the evening. Only 31% of the workday rides start in rush hour. A weekend day carries 84% of a workday. Students are away in July, and people were trying out something new.

## More than a third of the rides were for the ride

Every pair of stands has a time that a direct ride needs. In Tartu 37% of all rides took far longer than that, with detours, stops, or no hurry at all. In the Norwegian cities it is 14% to 16%.

It was not the free trial. People with a bus card or a yearly pass wandered as often (37% and 37%) as people who paid nothing (35%). Only day tickets stand out, with 61%.

> **How a ride is called wandering**
>
> Expected time comes from distance and climb of the likely route. The ratio of real to expected time falls into two overlapping bell curves, a narrow one around the direct ride and a wide one far to the right. Each ride belongs to the wide one with some probability, and the share is the average of those. Rides back to the same stand are not counted here. They would add another 11% of all rides.

## For one night there was a station called Metallica

On 18 July the band played on the old airfield outside the city. The data has a stand that exists only that day, named after the car park beside it. 178 bikes came before and during the show, 137 left again, 99 of them after ten at night.

Researchers later used the GPS points of that day to map where the crowd went.

## The motor cancels the hill

Tartu ran two kinds of bikes on the same hills in the same weeks, which makes it a clean experiment. On a regular bike the climb costs 23% more time than the way down at a slope of about two percent, likely between 16% and 40%. On an electric bike it costs 1%, and the likely range from −5% to +8% includes nothing at all.

The effect reaches the trucks. Regular bikes drift downhill and pile up at the bottom, 0.3 points for every ten metres. Electric bikes stay where they are. In Bergen, without motors, the drift is 8.0 points.

## Riders pay ten percent extra for a calmer street

On four days the bikes sent their position every 5 seconds, 1.5 million points in all. Matched to the street map, that gives 11,921 rides with a known path. The typical ride is 10% longer than the shortest way, and the extra metres buy something: 43% of the distance is on cycling infrastructure instead of 29%, and only 5% on main roads instead of 19%.

### What a metre feels like

Search for the street prices that make the cheapest path look most like the paths people rode, and you read their taste. A metre beside heavy traffic feels like 1.8 metres. A metre on a cycle path feels like 69 centimetres. Every metre of climb is worth a detour of 11 metres.

## The interesting part

Can a machine ride like the people of Tartu? It learned from 18, 19 and 25 July. Then it was asked about Friday the 26th, 3,065 rides it had never seen.

## Given start and end, which streets?

The shortest path shares 54% of the way with the real ride. Prefer streets that others used and it is 59%. The best model collects up to ten candidate paths, among them real rides of other people, and learns to pick one. It gets 60%. If it may name three, the best of them shares 68%.

That sounds modest until you ask how much two people agree. Take two rides between the same stands and they share 55% of the way. On those rides the model reaches 61%. It knows you better than the person who rode there yesterday.

### Right at every corner, lost at the end

Another model decides turn by turn. At a single junction it is right 87% of the time. Let it ride alone from start to end and it shares only 55% of the path. One wrong corner and every later one is asked from the wrong street. Small errors do not add up on a ride, they multiply.

What helps most is memory: what others did next on the same piece of street carries 66% of the decision.

## Halfway there, the bike gives itself away

Now hide the end. All the model sees is where the bike has been so far. Drag the ride forward and watch the list of likely ends shrink.

### From one kilometre and a half to five hundred metres

At the moment of unlocking, the first guess is right for 8% of the rides and off by 1,600 metres in the middle case. Halfway through the ride it is right for 29% and off by 516 metres. At 80% of the way it is right for 63%.

An operator could use this. A stand that is about to fill up is known minutes before the bikes arrive.

## One month is not enough to learn a city

My thesis asks whether knowing the streets helps to forecast how many bikes will leave each stand of Tartu. With three weeks to learn from, no trained model beats a plain rule: what this stand usually does at this hour, refreshed every night. My reading: the models learn the weather of particular days and mistake it for a law.

So I let the same network learn elsewhere, on millions of rides in Oslo, Bergen, Trondheim and Helsinki, and then forecast Tartu without any training there. After three days of local rides to look at, it beats the plain rule and every network trained in Tartu.

With all 24 days before the test it explains 59% of the change, the rule 56% and the network trained in Tartu 55%. Extra training in Tartu made it worse, probably because a few weeks teach it the weather of just those weeks.

How the two graphs work, and what they found with years of data, is in the [findings about all five cities](https://github.com/meliharik/nordic-bikes/blob/main/FINDINGS.md#two-graphs-of-the-same-city).

## How it was made

The city published every ride of July 2019 and the GPS points of 18, 19, 25 and 26 July. Weather is hourly from Open Meteo, streets and places are from OpenStreetMap, heights from open terrain tiles.

A path was kept when the matched streets stayed close to the points and the ride went somewhere: 11,921 of 18,988 rides with GPS. Round trips and rides that circle were left out, because a shortest path says nothing about them.

This is one month, the first one, in the middle of the holidays. It shows how a new system starts. It does not show an ordinary year.

**From the published file to the rides in this report**

|  |  |
| --- | ---: |
| Rows in workbook | 170,023 |
| Technician records | 10,060 |
| Unknown starts repaired from the last stop | 19,655 |
| False starts under one minute | 21,513 |
| Not at a public station | 1,036 |
| Longer than three hours | 340 |
| Trips kept | 137,047 |

## Sources

* Rides and GPS: Tartu City Government, CC BY-SA 3.0. Weather: Open Meteo, CC BY 4.0. Map data: OpenStreetMap contributors, ODbL.
* For the reasons: [launch on 8 June 2019 with 750 bikes](https://tartu.ee/en/news/tartu-bike-share-system-to-launch-on-8-june), [the night lock](https://mobilitylab.ut.ee/?p=1175), [the temporary stand for the concert](https://interregeurope.eu/sites/default/files/2024-11/Tartu%20smart%20bike%20share%20by%20Sven%20Tobreluts%20from%20the%20Association%20of%20Municipalities%20of%20Tartu%20County%2C%20Estonia.pdf).

## All the numbers

### Tartu by year

| Year | Rides | Stands | Open days | Rides per open day | Median minutes | Rush hour share | Weekend day against workday | Round trips |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2019 | 137,047 | 70 | 31 | 4,421 | 13.7 | 31% | 84% | 11.2% |

### What the way between two stands does to the number of rides

With the 95 percent range.

|  | Tartu |
| --- | ---: |
| Cycling infrastructure all the way | +35% (+23% to +47%) |
| Main road all the way | −90% (−94% to −81%) |
| Ten metres more of climbing and descending | −7% (−8% to −5%) |

### Hills, trucks, wandering, surroundings

|  | Tartu |
| --- | ---: |
| Balance lost per ten metres of height, points | 0.0 |
| Bikes moved by truck per 100 rides, at least | 0.8 |
| and at most | 2.9 |
| Rides that wander | 37% |
| Station demand explained by surroundings | 19% |

### Tartu: what surrounds the busy stands

Change in rides for one typical step up in each feature.

|  | Effect | 95 percent range |
| --- | ---: | ---: |
| Shops | +9% | +2% to +22% |
| Cafes and restaurants | +7% | +4% to +52% |
| Height above sea | −6% | −18% to +1% |
| Offices | +6% | −2% to +29% |
| Homes, counted by floors | +6% | −1% to +23% |
| Sports halls and gyms | +3% | −7% to +12% |
| Distance from the centre | −3% | −10% to +7% |
| University buildings | −2% | −12% to +9% |
| Hotels and sights | −2% | −29% to +1% |
| Train or metro stop | +2% | −2% to +3% |
| Distance to water | +1% | −6% to +21% |
| Other stations within 500 m | −1% | −14% to +5% |

### Where is this bike going?

Right at the first guess / among the first five.

|  | Tartu |
| --- | ---: |
| random guess | 1.4% / 7.2% |
| most popular station | 5.7% / 18.1% |
| habit of the origin | 10.5% / 31.4% |
| habit at this moment | 11.0% / 32.3% |
| habit, updated nightly | 11.0% / 32.5% |
| habit and network | 11.0% / 32.9% |
| test rides | 30,735 |

### How long will the ride take? Typical miss in minutes

|  | Tartu |
| --- | ---: |
| one speed for everybody | 4.85 |
| usual time of the pair | 4.67 |
| boosted trees | 4.84 |

### How many bikes will leave each stand? Explained change

|  | Tartu |
| --- | ---: |
| same hour last week | 6.1% |
| usual level | 56.3% |
| usual level, scaled by the last day | 57.0% |
| boosted trees | 52.8% |
| network, no graph | 50.8% |
| station graph | 52.3% |
| station and route graph | 55.3% |
| two graphs, streets hidden | 54.3% |
| two graphs, streets shuffled | 55.0% |
| ceiling | 77.0% |

Both graphs, by how far ahead:

|  | Tartu |
| --- | ---: |
| 1 hour | 57.3% |
| 3 hours | 54.9% |
| 6 hours | 55.0% |
| 24 hours | 53.8% |

Reduction of the squared error, with the 95 percent range from drawing whole test days again:

|  | Tartu |
| --- | ---: |
| station graph, against network, no graph | +3.07% (+2.27% to +3.96%) |
| station and route graph, against station graph | +6.18% (+1.11% to +10.64%) |
| station and route graph, against network, no graph | +9.06% (+4.13% to +13.32%) |
| station and route graph, against two graphs, streets hidden | +2.19% (+0.41% to +3.86%) |
| station and route graph, against two graphs, streets shuffled | +0.63% (−0.04% to +1.38%) |
| station and route graph, against boosted trees | +5.20% (−5.61% to +16.41%) |
| boosted trees, against usual level | −7.87% (−17.16% to +0.32%) |

### What each piece of knowledge adds, one day ahead

Points of explained change on top of the line before. In brackets the 95 percent range of the squared error that it removes.

|  | Tartu |
| --- | ---: |
| the habit alone explains | 56.3% |
| the last hours and days | −1.6 (−13.0% to +3.3%) |
| the calendar | −0.8 (−6.0% to +2.2%) |
| the weather | −4.5 (−23.2% to +1.9%) |
| what is around | −0.9 (−7.2% to +3.8%) |

### How well can a stand without a past be guessed?

Explained difference between stands the model has never seen, as one kind of knowledge after another is added.

|  | Tartu |
| --- | ---: |
| place in the city | 18.5% |
| what is around | 33.9% |
| the streets | 34.9% |
| the streets, shuffled | 34.4% |
| added by the streets, points | +1.1 (−1.2 to +3.3) |

### Tartu with a borrowed network

Explained change in the last week of July, by days of local history. All networks use both graphs.

| Days | Usual level | Trained in Tartu | Trained elsewhere | Elsewhere, then tuned |
| --- | ---: | ---: | ---: | ---: |
| 1 | 28.1% | below zero | 25.1% | below zero |
| 2 | 45.0% | below zero | 26.8% | below zero |
| 3 | 47.3% | 51.6% | 55.3% | 33.1% |
| 7 | 51.8% | 51.9% | 58.0% | 55.3% |
| 14 | 54.7% | 54.4% | 58.9% | 57.4% |
| 24 | 56.3% | 54.7% | 59.4% | 58.5% |

Squared error saved by the network trained elsewhere, with the 95 percent range from drawing the seven test days again:

| Days | Against the usual level | Against the network trained in Tartu |
| --- | ---: | ---: |
| 3 | +15.2% (+5.9% to +26.1%) | +7.6% (+0.5% to +16.0%) |
| 7 | +12.7% (+3.0% to +24.8%) | +12.6% (+5.0% to +20.6%) |
| 14 | +9.3% (−0.4% to +19.8%) | +9.9% (+2.3% to +17.4%) |
| 24 | +7.2% (+1.6% to +14.1%) | +10.4% (+1.5% to +18.0%) |
