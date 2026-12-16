# Typology index (30 types)

Pick the type, then the scale band (small, medium, large), then ask
the threshold questions in the profile. Occupancy is an IBC
tendency, not a ruling. Separation intensity: low, medium,
medium-high, high, extreme (separation itself is the safety rule).

| Id | Type | Occupancy tendency | Separation | Scale sensitivity | Aliases |
|---|---|---|---|---|---|
| `hospital` | Hospital | I-2 | extreme | extreme | medical center, inpatient hospital, general hospital |
| `clinic` | Clinic | B | medium-high | high | outpatient clinic, medical office building, MOB, ambulatory care, surgery center, ASC |
| `airport-terminal` | Airport Terminal | A-3, B, M | extreme | extreme | terminal, airport, concourse |
| `museum` | Museum | A-3 | high | high | art museum, gallery, exhibition hall building |
| `office` | Office | B | medium | medium | office building, workplace, headquarters |
| `apartment-multifamily` | Apartment / Multifamily | R-2 | medium | high | multifamily, apartment building, residential tower, condominium |
| `single-family-house` | Single-Family House | R-3 | low | medium | house, detached house, villa, residence |
| `school-k12` | School (K-12) | E | high | high | school, elementary school, high school, primary school |
| `university-building` | University Building | B | medium-high | high | college building, faculty building, campus building, lecture hall building |
| `hotel` | Hotel | R-1 | high | high | resort, motel, lodging |
| `retail-store` | Retail / Store | M | medium | medium | shop, store, retail |
| `shopping-mall` | Shopping Mall | M | high | high | mall, shopping centre, shopping center, strip center |
| `library` | Library | A-3 | medium | high | public library, branch library, central library |
| `courthouse` | Courthouse | A-3, B | extreme | high | court building, court |
| `fire-station` | Fire Station | B, S-2 | high | medium | firehouse, fire hall |
| `police-station` | Police Station | B | extreme | high | police headquarters, substation, precinct |
| `parking-garage` | Parking Garage | S-2 | medium | medium | parking structure, car park, garage |
| `warehouse-logistics` | Warehouse / Logistics | S-1, S-2 | medium-high | high | warehouse, distribution center, logistics center, fulfillment center |
| `factory-industrial` | Factory / Industrial | F-1, F-2 | high | high | factory, industrial building, plant, manufacturing |
| `laboratory` | Laboratory | B | high | high | lab, research laboratory, wet lab |
| `data-center` | Data Center | B, S | high | high | datacenter, server farm, colo, colocation |
| `theater-performing-arts` | Theater / Performing Arts | A-1 | high | high | theatre, theater, concert hall, opera house, performing arts center |
| `stadium-arena` | Stadium / Arena | A-5, A-4 | high | high | stadium, arena, ballpark, sports venue |
| `church-worship` | Church / Worship | A-3 | medium | medium-high | church, worship, chapel, mosque, synagogue, temple |
| `restaurant` | Restaurant | A-2 | medium-high | medium | cafe, dining, food service, bar |
| `senior-living` | Senior Living | R-4, I-1, I-2 | medium-high | high | assisted living, nursing home, CCRC, memory care, retirement community |
| `childcare` | Childcare | E, I-4 | high | medium | daycare, preschool, kindergarten, nursery school |
| `transit-station` | Transit Station | A-3 | high | high | station, metro station, subway station, rail station, bus station |
| `convention-center` | Convention Center | A-3, A-2 | high | high | exhibition center, conference center, expo center |
| `mixed-use` | Mixed-Use | multiple | high | extreme | mixed use, TOD, urban complex, podium tower |

Profile files live in `references/profiles/<id>.md`.
Machine-readable source: `data/typologies.json`.
