# German historical DOP archives vs. local OrthoTrack scenes

Investigated 2026-11-24. Everything below was read from local files or from the requests in the log; anything not verified is labelled so.
Probe artefacts (caps XML + 9 tiny crops, 412 KB) are in `/home/nadavo/german-dop-probe/` (not `/tmp`, because the session forbids writing to `/tmp`).

## 1. Verdict

**No other state is needed, and none overlaps.** Every locally held OrthoTrack/MovingDrone scene lies in Berlin (10 scenes) or on the Berlin/Brandenburg border (airport10 = BER). Their multi-year DOP stacks (2011–2025) are already on disk with registration. Other-state archives (BY, NW, BW, NI, SN, TH, …) cannot overlap these footprints.
Only the Berlin/Brandenburg providers are relevant; the sections below cover them in detail.

## 2. Local scenes (source: `localization-models/data/workbench/datasets/*/orthotrack/{metadata,source/meta}.json`, `manifest.yaml`)

All are MovingDrone (CVG) **photorealistic mesh-rendered** flights, not captured drone video (`manifest.yaml: imagery_source: official_rendered, synthetic: true`; `docs/orthotrack.md`). Query acquisition date is not recorded. CRS is EPSG:25833 everywhere. Raster GSD is 0.2 m everywhere (`dops.*.gsd`).
There are 13 indexed variants over 11 scenes; the second `berliner_dom4` and `Lohmuehlenbruecke` variants carry only the 2020/2023 stacks and are duplicates. Frozen pairs in `pointmatch-atlas/data/orthotrack/` are only 4 (suburban9 frames 1, 2, 119 against DOP 2025; mitte21 frame 0 against DOP 2024). Those 4 pairs carry exact affines (`custom_pairs.json`).
Bbox is `utm_offset + dops.bounds`; this ignores grid convergence (~0.025 rad), so it is approximate to a few tens of metres. suburban9 and mitte21 have exact affines (suburban9 origin 376045.944, 5817708.961; mitte21 391275.937, 5819123.155). Footprints are 0.44–2.19 km², larger than the 1 km² crop limit, so crop inside them.

| Scene (dataset id) | Split | Origin lat, lon | Approx. bbox E (m) | Approx. bbox N (m) | km² | DOP years held locally |
|---|---|---|---|---|---|---|
| suburban9 (7ef5f777757b8102) | test_inPlace | 52.4919, 13.1808 | 376046–376937 | 5816906–5817709 | 0.72 | 2011, 2013–2025 (14) |
| mitte21 (84bf3ffef4a9e864) | test_inPlace | 52.5071, 13.4051 | 391276–392229 | 5818158–5819123 | 0.92 | 2011, 2013–2025 (14) |
| berliner_dom4 (720e3e316486c200; variant c9cb564409fa1d4c) | test_inPlace | 52.5215, 13.4022 | 390851–392340 | 5819595–5820902 | 1.95 | 2011, 2013–2025 (14; variant: 2020, 2023) |
| schloss_charlottenburg10 (a20f205efc27f6ef) | test_inPlace | 52.5206, 13.2959 | 383962–384797 | 5819894–5820725 | 0.69 | 2011, 2013–2025 (14) |
| industrial9 (f8776aec53b9abc3) | test_inPlace | 52.5339, 13.2464 | 380235–381874 | 5821196–5822533 | 2.19 | 2011, 2013–2025 (14) |
| wienerstr (2c5f578c44eb79b0) | test_outPlace | 52.4940, 13.4384 | 393594–394376 | 5816698–5817556 | 0.67 | 2011, 2013–2025 (14) |
| Lohmuehlenbruecke (8f74c72bdf1c7320; variant 0c38e250bc1880a3) | test_outPlace | 52.4903, 13.4417 | 393523–394879 | 5816106–5817313 | 1.64 | 2011, 2013–2025 (14; variant: 2020, 2023) |
| elsenstr (0258d21e0c946de5) | test_outPlace | 52.4852, 13.4472 | 394145–394972 | 5815748–5816540 | 0.65 | 2011, 2013–2016, 2018–2025 (13; no 2017) |
| estrel (1972cd1f808e963d) | test_outPlace | 52.4736, 13.4591 | 394780–395899 | 5814322–5815350 | 1.15 | 2011, 2013–2025 (14) |
| kiefholzstrasse (5048ffb8f9fb9311) | test_outPlace | 52.4840, 13.4620 | 395217–395899 | 5815657–5816302 | 0.44 | 2011, 2013–2025 (14) |
| airport10 (6cd7118e4d52b471) | train | 52.3651, 13.5151 | 398266–399521 | 5802050–5803327 | 1.60 | 2013, 2020, 2023 (3) |

Other datasets in the workbench (South Building, DL3DV, a "Harbor district" synthetic flight) have no orthophoto/CRS metadata and are not OrthoTrack scenes. The two OrthoLoC demo samples (`project-hub/data/research-radar/iteration-sources/ortholoc-{samedomain,crossdomain}.npz`, ids `L34_R0057`, `L15_R0175`) contain no CRS, bbox or date (keys: image_query, point_map, image_dop, dsm, scale 0.165/0.18 m, extrinsics, intrinsics, …). Their geography and DOP year cannot be derived locally, and we do not hold the full OrthoLoC set. The OrthoLoC README/project page name Bavaria, Berlin, Hesse, Hamburg, NRW and Baden-Württemberg (plus US) as geodata sources. Whether any OrthoLoC location coincides with a MovingDrone scene is **unverified**.

Existing helper code: `pointmatch-atlas/temporal_survival/prepare.py` freezes only suburban9 (DOP 2025 `geobasis-bb`, 2016 and 2011 `berlin-gdi`). It reads the already-installed `dop/YYYY.jpg` files and makes no network requests. `localization-models/drone_loc/orthotrack_historical*.py` plus the experiment under `data/workbench/historical/` already cover 139 scene/year pairs.

### Provenance recorded per scene (`source/meta.json`, `data/orthotrack-official-test/scenes/*/meta.json`)

- 2011–2024 come from provider `berlin-gdi`. 2025 comes from `geobasis-bb` tiles `data.geobasis-bb.de/geobasis/daten/dop/rgbi_tif/dop_33xxx-58xx.zip` (licence `dl-de/by-2-0`, `capture_date` 2025-08-12; the suburban9 west tiles are 2024-05-01).
- Per-year capture dates are not recorded (the field is the year, or absent, for 2011–2024). The scene metadata flags 2013/2020/2022/2023/2024 as trueDOP where present, which is not independently verified.
- The nominal reference year is 2025 for every test scene (airport10 and the variants: 2023). Caveat: the frozen Atlas pair for mitte21 uses 2024, while `metadata.json` says `dop_year` 2025.

## 3. Provider availability at the scene footprints (verified by request)

| Provider | Service | Years found | GSD | Licence (from capabilities) | Access | Covers scenes |
|---|---|---|---|---|---|---|
| Berlin GDI (SenStadt) | `gdi.berlin.de/services/wms/{dop,truedop}_YYYY`, WMS 1.3.0, EPSG:25833 | dop: 2002 (b/w, 0.40 m), 2004 (0.25), 2006 (b/w, 0.15), 2007, 2009, 2010, 2011, 2012, 2014, 2015, 2016, 2017, 2018, 2019, 2021; truedop: 2013, 2022, 2023, 2024. **2020 and 2025: not found under the names tried.** Names not tested: 2000, 2001, 2003, 2005, 2008, 2013 non-true | 0.20 m for 2007 and later (0.15 for 2006 b/w, 0.25 for 2004, 0.40 for 2002 b/w), as stated in the abstracts | dl-de/zero-2.0, "no access restrictions" | open, no auth | all 10 Berlin scenes |
| Berlin ATOM tiles | `fbinter.stadt-berlin.de/fb/atom/DOP/dop20true_rgbi_YYYY/bilder/*.jp2` (2 km tiles) | 2022, 2023, 2024 (via `blattschnitt` GetFeatureInfo); 2021 under `dop20rgb_2021` | 0.2 m | as above | open; one tile is 80 MB (not downloaded) | same |
| Brandenburg LGB `dop20c` cache WMS | `isk.geobasis-bb.de/mapproxy/dop20c/service/wms`, layer `bebb_dop20c` | a single current mosaic (covers Berlin and BB; vintage not stated) | 0.2 m | dl-de/by-2-0, attribution "GeoBasis-DE/LGB" (plus "Geoportal Berlin" if Berlin data) | open | all, including airport10 |
| Brandenburg Atom/OpenData | `data.geobasis-bb.de/geobasis/daten/dop/{rgbi_tif,rgb_jpg}/` | current DOP tiles only (listing shows no year archive); `bb_dop_aktualitaet.pdf` (334 kB) lists flight currency, not parsed | 0.2 m | dl-de/by-2-0 | open | 2025 stacks |
| Brandenburg historical (LGB "Luftbilder historisch") | Geobroker order; "Geodienste" | historical DOP at 20/40/50/100 cm, 1940s to present (page text) | 0.2–1 m | dl-de/by-2-0 | "standard delivery free of charge", but order-based (Geobroker/Kundenservice); not an open WMS (nothing verified beyond the page text) | would give older airport10 vintages (unverified) |

**Airport10 note.** The Berlin WMS returns a blank white image at the airport10 centre (E 398900, N 5802700), for both `dop_2011` and `truedop_2023`. The scene is outside Berlin's mask. Yet the recorded `berlin-gdi` 2013/2020 sources exist locally for airport10, and I could not reconstruct where they came from. The BB cache returns a real image there.

**Other states (existence only, none overlaps).** I read capabilities for the following. They were not tested against any scene footprint.

| State | Service result | Years | Licence in capabilities |
|---|---|---|---|
| NRW | `wms_nw_dop` ok; `wms_nw_hist_dop` ok: 73 yearly layers `nw_hist_dop_1951…2024` (1965 absent) | 1951–2024 | 1951–69 dl-de/by-2.0; from 1970 dl-de/zero-2.0 |
| Bavaria | `geoservices.bayern.de/od/wms/dop/v1/dop20` ok; layers `by_dop20c/g/cir` | current only | CC BY 4.0 |
| Baden-Württemberg | `owsproxy.lgl-bw.de/.../WMS_LGL-BW_ATKIS_DOP_20_C` ok; `IMAGES_DOP_20_RGB` | current only | dl-de/by-2-0 |
| Niedersachsen | `opendata.lgln.niedersachsen.de/doorman/noauth/dop_wms` ok; `ni_dop20` | current only | CC BY 4.0 |
| Sachsen | `geodienste.sachsen.de/wms_geosn_dop-rgb/guest` ok; `sn_dop_020` | current only | free of charge, Sachsen terms |
| Thüringen | `geoproxy.geoportal-th.de/geoproxy/services/DOP20` ok; `th_dop20cir/pan/th_dop` | current only | CC BY 4.0 |
| Mecklenburg-Vorpommern | `geodaten-mv.de/dienste/adv_dop` ok; `mv_dop` | current only | MV terms (attribution) |
| Bremen | `wms_dop20_2023` ok | 2023 only | CC BY |
| Schleswig-Holstein | `WMS_SH_DOP20col_OpenGBD` ok; `sh_dop20_rgb` | current only | CC BY 4.0 |
| Hessen, Hamburg, Sachsen-Anhalt (403), BKG DOP40 (`ERROR_UNKNOWN_SERVICE`) | my guessed URLs did not work | **not verified** | not verified |

"Current only" means a single layer in the capabilities; older years may exist as separate services that I did not search for.

## 4. Scene × provider × years × GSD × licence × access × verified-by

| Scene | Provider that serves it | Years available (verified) | GSD | Licence | Access | Verified by |
|---|---|---|---|---|---|---|
| suburban9 | Berlin GDI | 2011–2019, 2021–2024 (WMS); 2025 locally from BB | 0.2 | dl-de/zero-2.0 (BE), dl-de/by-2-0 (BB 2025) | open | R4–R7 (crops at E376400–376500, N5817300–5817400); local registration check below |
| mitte21, berliner_dom4, schloss_charlottenburg10, industrial9, wienerstr, Lohmuehlenbruecke, elsenstr, estrel, kiefholzstrasse | Berlin GDI | same service list as above. I did not issue GetMap at these footprints; coverage follows from the Berlin-wide WMS bbox (lon 13.048–13.767, lat 52.316–52.685), which contains all their origins | 0.2 | as above | open | R1–R3 (bbox in capabilities) only; footprint not tested |
| airport10 | BB `dop20c` (current only); BB historical by order | WMS gives one current mosaic (visible leaf-on field/airport apron). Local 2013/2020/2023 are of unverified origin | 0.2 | dl-de/by-2-0 | open (current) / order-based (historical) | R8 (blank in Berlin WMS), R9 (BB real image) |

**Registration check against the local stack (suburban9).** For each year I compared a 500×500-px crop from the WMS (100 m at 0.2 m/px) with the same window of the local `dop/YYYY.jpg`, using normalized cross-correlation and phase correlation:

| Year | NCC | Offset (px, x/y) |
|---|---|---|
| 2011 | 0.960 | 0.01 / 0.97 |
| 2016 | 0.971 | -0.01 / 0.99 |
| 2013 (true) | 0.914 | 0.00 / 1.00 |
| 2024 (true) | 0.951 | 0.00 / 0.98 |

The WMS is the same imagery as the local stack. A constant ~1 px (0.2 m) y offset appears in all four years; I did not resolve whether it comes from my crop rounding or from the WMS pixel-centre convention, so treat registration as accurate to ≤1 px (0.2 m) only.
BB `dop20c` against local 2025: NCC 0.39, offset ~0. The cache image shows leaf-off conditions with long shadows, while the local 2025 tile is dated 2025-08-12 (leaf-on). So the `dop20c` cache is **not** the same vintage as the local 2025 and must not be used as a 2025 reference.

Visual check of crops: the 2011 crop shows leaf-off trees, building lean (non-true-ortho) and a vacant plot. The 2024 true-DOP crop at the same location is leaf-on, shows no lean, and has new buildings and a repaved street. The BB crop at suburban9 is leaf-off with strong shadows. The BB crop at airport10 shows a field, a tree row and a parking apron.

## 5. Which scenes can support a multi-year study without bulk download?

Verified yes (stack already local, Berlin WMS verified for the years listed): **suburban9, mitte21, schloss_charlottenburg10, industrial9, wienerstr, Lohmuehlenbruecke, elsenstr, estrel, kiefholzstrasse, berliner_dom4** (13–14 years each, 2011–2025, 0.2 m). For the Berlin WMS, only suburban9 footprints were requested; the others are inferred from the bbox.
Extra pre-2011 years (2002–2010; 0.15–0.40 m, some b/w) are available from the Berlin WMS and could widen the span to ~20 years. Only 2004 was requested, for suburban9 (crop `berlin_dop_2004_suburban9.jpg`); its tile content was not inspected.
Verified no / limited: **airport10** (3 local years only; Berlin WMS blank; historical via order from LGB; the `dop20c` cache is current only).

### Recommended cohort and crops

- Cohort: suburban9, mitte21, schloss_charlottenburg10, wienerstr, kiefholzstrasse. They give urban-density variety. Add industrial9 and estrel if extra variety is needed.
- Crops: one crop per scene, 800×800 m or smaller (≤0.64 km², at most 4000×4000 px at 0.2 m), cut from the local stack. Use 1024-px windows (205 m) for matcher input. For new vintages use WMS requests of ≤4000 px at 0.2 m.
- Years: all 13–14 local years, optionally plus the Berlin WMS 2004/2007/2009/2010 as an "old" end.
- Anchor: nominal 2025 (BB tile). For Berlin-only comparisons use 2024 true-DOP, since 2025 is a different provider/flight and a different product.

### Risks

1. **Query date unknown.** The mesh/rendered queries have no independent acquisition date; "year gaps" are relative to the latest reference only (`docs/orthotrack.md`). A study of drone vs older orthophoto is a rendering-vs-DOP-vintage test, not a real drone-to-old-photo test.
2. **Reference year already used by the benchmark.** The OrthoTrack default reference is DOP 2025 (airport10: 2023), and `localization-models` already ran a controlled sweep over every installed year (139 scene/year pairs; `docs/orthotrack.md`, `data/workbench/historical/`), including the published ablation (2011–2025). So, for these scenes, OrthoTrack-style historical references already exist; new providers add nothing except pre-2011 years and airport10.
3. **Provider/product confounds.** The 2013/2020/2022–24 imagery is trueDOP while others are not; 2025 is another provider; the `dop20c` cache vintage differs from the local 2025.
4. **OrthoLoC leakage.** The OrthoLoC dataset names Berlin as a source, but the local npz samples have no coordinates, so overlap with the MovingDrone scenes could not be tested. Its reference DOP year is **not stated** in the local README/project page; I did not find it.
5. **Licence.** The OrthoTrack data is CC BY-NC 4.0; the complete MovingDrone distribution has no standalone licence established (`docs/orthotrack.md`). Geodata are open (dl-de/zero-2.0 Berlin; dl-de/by-2-0 BB), so new crops are redistributable with attribution (BB) or freely (Berlin).
6. **Registration.** ~1 px offset noted above; 2011 and 2016 are not true ortho (building lean), which breaks the DSM assumption of the matcher.

## 6. Request log

All requests were GET with ≥0.3–1 s between them; responses cached in `/home/nadavo/german-dop-probe/caps` and `.../crops`.

| # | Request | Result |
|---|---|---|
| R1 | `https://gdi.berlin.de/services/wms/{dop,truedop}_{2011..2025}?service=WMS&request=GetCapabilities` | 200 for `dop_` 2011, 2012, 2014, 2015, 2016, 2017, 2018, 2019, 2021; `truedop_` 2013, 2022, 2023, 2024. 404 for every other combination, including all 2020 and 2025 names |
| R2 | `https://gdi.berlin.de/services/wms/dop_{2002,2004,2006,2007,2009,2010}?service=WMS&request=GetCapabilities` (also tried 2000, 2005, 2008: 404) | 200; titles list DOP40PAN 2002, DOP25RGB 2004, DOP15PAN 2006, DOP20RGB 2007/2009, DOP20RGBI 2010; bbox lon 13.0476–13.7674, lat 52.3164–52.6854; Fees: dl-de/zero-2.0; AccessConstraints: none |
| R3 | `https://gdi.berlin.de/services/wms/truedop_2023?service=WMS&request=GetCapabilities` | 200; `truedop_2023` + `blattschnitt` layers; CRS 25833/25832/4326/3857/4258; "0,20 m, ±0,4 m" |
| R4 | `https://gdi.berlin.de/services/wms/dop_2011?service=WMS&version=1.3.0&request=GetMap&layers=dop_2011&styles=&crs=EPSG:25833&bbox=376400,5817300,376500,5817400&width=500&height=500&format=image/jpeg` | 200 JPEG 500×500 |
| R5 | same with `dop_2016`, `truedop_2013`, `truedop_2024`, `dop_2004` | 200 JPEG 500×500 each |
| R6 | `https://gdi.berlin.de/services/wms/{truedop_2022,truedop_2023,truedop_2024,dop_2021}?service=WMS&version=1.3.0&request=GetFeatureInfo&layers=blattschnitt&query_layers=blattschnitt&styles=&crs=EPSG:25833&bbox=376400,5817300,376500,5817400&width=100&height=100&i=50&j=50&info_format=text/xml` | tile id `376_5816` and a `download` URL only; **no acquisition date** |
| R7 | `HEAD https://fbinter.stadt-berlin.de/fb/atom/DOP/dop20true_rgbi_2024/bilder/dop20rgbi_33_376_5816_2_be_2024.jp2` | 200, 80,050,468 bytes (not downloaded). Guessed 2013, 2020, 2025 tile names: 404. The `.../atom/DOP/` index: 403 |
| R8 | `GetMap` `dop_2011` and `truedop_2023` at `bbox=398850,5802650,398950,5802750`, 500×500 | 200 but **blank white** (mean 255, std 0): outside Berlin |
| R9 | `https://isk.geobasis-bb.de/mapproxy/dop20c/service/wms?service=WMS&request=GetCapabilities`, then `GetMap` `layers=bebb_dop20c` at the suburban9 bbox (R4) and the airport10 bbox (R8) | 200; layers `bebb_dop20c`, `bb_dop_info`; AccessConstraints dl-de/by-2-0; crops are real images (airport10 mean 123.5, std 20.0). `GetFeatureInfo` on `bb_dop_info`: HTTP 5xx error page |
| R10 | `https://data.geobasis-bb.de/geobasis/daten/dop/`; `.../information/aktualitaeten/bb_dop_aktualitaet.pdf` (HEAD only); `https://geobasis-bb.de/lgb/de/geodaten/luftbilder/luftbilder-historisch/` | 200; sub-directories `rgbi_tif/`, `rgb_jpg/`; PDF 334,328 B; historical page text (variants, 20–100 cm, costs, Geobroker) |
| R11 | `https://isk.geobasis-bb.de/ows/{dop20_wms,dop20c_wms,dop_hist_wms}?service=WMS&request=GetCapabilities` | 404 (guessed names) |
| R12 | Other states, `GetCapabilities`: `www.wms.nrw.de/geobasis/wms_nw_dop`, `.../wms_nw_hist_dop`, `geoservices.bayern.de/od/wms/dop/v1/dop20`, `owsproxy.lgl-bw.de/owsproxy/ows/WMS_LGL-BW_ATKIS_DOP_20_C`, `opendata.lgln.niedersachsen.de/doorman/noauth/dop_wms`, `geodienste.sachsen.de/wms_geosn_dop-rgb/guest`, `www.geoproxy.geoportal-th.de/geoproxy/services/DOP20`, `www.geodaten-mv.de/dienste/adv_dop`, `geodienste.bremen.de/wms_dop20_2023`, `dienste.gdi-sh.de/WMS_SH_DOP20col_OpenGBD` | all 200 (summary in §3) |
| R13 | Failed guesses: `gds.hessen.de/wms/Hessen/DOP`, `geodienste.hamburg.de/{HH_WMS_DOP20,wms_dop20}`, `geodatenportal.sachsen-anhalt.de/.../ST_LVwA_WMS_DOP20/guest` (403), `sg.geodatenzentrum.de/wms_dop40` (400 `ERROR_UNKNOWN_SERVICE`), `geoservices.bayern.de/wms/v2/ogc_dop20.cgi` (404) | not verified; correct endpoints not found |

Local comparisons (R4/R5 crops against `localization-models/.../7ef5f777757b8102/orthotrack/source/dop/{2011,2013,2016,2024,2025}.jpg`) were done with numpy/OpenCV (NCC and phase correlation); the figures are in §4.

## 7. Recommended next step

Do not add other states. Build the temporal-recognizability cohort from the existing local stacks for suburban9, mitte21, schloss_charlottenburg10, wienerstr and kiefholzstrasse (≤0.64 km² crops, 13–14 years). If a wider time span is wanted, add Berlin WMS 2004–2010 using the `dop_YYYY` GetMap pattern in R4/R5, and first verify the footprint and the ~1 px offset per scene.
