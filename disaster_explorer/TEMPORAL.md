# Temporal collections

A temporal collection is a set of scenes, each observed at several dates on one pixel grid.
Importers write `data/temporal/<id>/manifest.json` and assets; the server (`temporal.py`)
exposes `/api/temporal`, `/api/temporal/<id>` and `/data/temporal/<id>/scenes/<scene-id>/…`
(and `…/probes/<scene-id>/…`). Scenes whose `split` is not `train` or `val` are never served.

```jsonc
{
  "schema": "temporal-collection/v1", "id": "pdok-nl", "title": "…", "description": "…",
  "source": "url", "license": "text or url", "credit": "…", "availability": "installed",
  "split_protocol": "path or description of the frozen assignment (or 'pilot-cohort-v1: all train')",
  "scenes": [{
    "id": "nl-001", "title": "…", "split": "train|val|test", "category": "urban-growth|…",
    "region": "…", "cohort_selected_by": "rule independent of matcher output",
    "registration": "georeferenced-identical | native-pair",   // pixel-identical grid or not
    "crs": "EPSG:28992", "bounds": [xmin, ymin, xmax, ymax], "size": [w, h], "gsd_m": 0.25,
    "frames": [{                                                  // sorted by acquisition date
      "id": "2019", "date": "2019-04-12", "date_precision": "day|month|year|unknown",
      "date_source": "where the date came from", "url": "scenes/nl-001/2019.png",
      "sha256": "…", "sensor": "…", "gsd_m": 0.25, "source_url": "exact request URL", "fetched_at": "ISO"
    }],
    "overlays": [{"id": "footprints", "kind": "polygons", "url": "scenes/nl-001/footprints.json",
                  "frame_ids": ["2019"], "coordinate_space": "pixel|crs"}]
  }]
}
```

Rules: no invented dates, bounds or labels (use `null`/`unknown`); frame images of one scene must
share size and bounds when `registration` is `georeferenced-identical`; assets are cached and
re-fetchable from `source_url`; test scenes may be listed in the manifest but are filtered out.

For the disaster imports, `scripts/build_temporal_disaster.py <zackenberg|noaa|crasar>`
publishes prepared map epochs from the eligible catalog, not unregistered camera
frames. It preserves grid CRS, bounds, size, dates and provenance, checks the
size of every raster and records a SHA-256. Cross-collection inputs must have
the same research split. Their parent memberships are checked again when the
Temporal Lab serves the derivative. A shared pixel grid supports comparing map
appearance; it does not prove a physical landmark survived or supply a query
camera pose. The exporter does not create probe scores.

Probe results (forced-landmark probing) are JSON under `scenes/../probes/<scene-id>/<model>.json`
with `schema: "temporal-probe/v1"`, the landmark set (ids, anchor-frame pixel xy, selection rule),
and per frame: predicted xy (null if no prediction), error in anchor-frame pixels, confidence/
similarity, and `survived` under the stated threshold. Landmarks are chosen from the anchor frame
before any model runs.
