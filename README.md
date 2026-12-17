# guideme-tiles

Slope and aspect tiles for the Guideme ski touring app, built from the
Valle d'Aosta 2 m digital terrain model. Served with GitHub Pages at
`https://marci6.github.io/guideme-tiles/c/{z}/{x}/{y}.png`.

## Encoding

- Web Mercator XYZ tiles, 256 px, zoom 11 to 15 (about 3.3 m per pixel at zoom 15).
- Greyscale PNG, one byte per pixel: `value = slope_class * 8 + aspect_sector`.
  Value 255 is transparent (no data).
- Slope classes, whole degrees: 0 `<10`, 1 `10-26`, 2 `27-29`, 3 `30-34`,
  4 `35`, 5 `36-39`, 6 `40-44`, 7 `>=45`.
- Aspect sectors (downslope direction): 0 N, 1 NE, 2 E, 3 SE, 4 S, 5 SW, 6 W, 7 NW.
- Below zoom 15 each pixel keeps the highest value of the four under it, so
  steep ground stays visible when zoomed out.

`c/tiles.json` holds the same description, the bounds and the tile counts.

The tiles are made by `pipeline/lidar_tiles.py` in the Guideme repository.

## Source and licence

Derived from the **DTM 2005/2008, passo 2 m** (orthometric heights,
EPSG:23032) of the **Regione Autonoma Valle d'Aosta**, published as open
data under the **Creative Commons Attribution 4.0** licence
(https://creativecommons.org/licenses/by/4.0/). Download page:
https://mappe.regione.vda.it/pub/geonavitg/geodownload.asp

Changes made: slope and aspect computed with Horn's method on the 2 m grid,
classified, reprojected to Web Mercator and cut into tiles. The tiles are
shared under the same CC BY 4.0 licence. Credit:
"Pendenze 2 m © Regione Autonoma Valle d'Aosta (CC BY 4.0)".

The Chamonix valley (French side, about 6.70-7.05 E, 45.78-46.06 N) is
in the same tiles, made by `pipeline/neighbour_slopes.py` from **IGN RGE
ALTI** (1 m where available, Geoplateforme altimetry service), Licence
Ouverte / Open Licence Etalab 2.0
(https://www.etalab.gouv.fr/licence-ouverte-open-licence): elevations
sampled at 2 m in Lambert 93, averaged onto the zoom-15 Web Mercator
grid, smoothed with a 3 x 3 mean, slope and aspect with Horn's method, cut to the French avalanche zones.
Where both exist, the Valle d'Aosta data wins. Credit: "Pendenze
Chamonix © IGN RGE ALTI (Licence Ouverte)".

The original elevation survey dates from 2005/2008: later changes to the
terrain are not included. These tiles are a planning aid and do not say
whether a slope is safe.

## Ski touring itineraries

`routes/routes.geojson` holds the ski touring itineraries of
[camptocamp.org](https://www.camptocamp.org) inside the avalanche bulletin
zones of Valle d'Aosta, the French massifs and the Swiss (Valais) regions
near it: lines where Camptocamp has a track, points otherwise, with title,
elevations, climb, grades and aspects. Each feature has its Camptocamp `id`
(page: `https://www.camptocamp.org/routes/{id}`).

Content by the camptocamp.org contributors, **CC BY-SA 3.0**
(https://creativecommons.org/licenses/by-sa/3.0/); this file is shared under
the same licence. Updated weekly by `.github/workflows/routes.yml` with
`scripts/c2c_routes.py` (zones in `zones/`, EAWS micro-regions, CC0).

## Webcams

`webcams/webcams.geojson`: public webcams over Valle d'Aosta and the
French and Swiss areas near it, from the Windy Webcams API
(`scripts/webcams.py`, weekly workflow `webcams.yml`, needs the repository
secret `WINDY_API_KEY`). Each point has the webcam id, title, place, the
URL of its current image on imgproxy.windy.com, its windy.com page and
today's timelapse. Webcams provided by windy.com: show the credit and link
to the webcam page.
