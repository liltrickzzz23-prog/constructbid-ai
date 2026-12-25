# zip_points.json.gz

ZIP code reference points (latitude, longitude, state) for approximate distances only.

- Source: the `zipcodes` Python package, version 1.3.0 (MIT License, https://github.com/seanpianka/zipcodes),
  file `zipcodes/zips.json.bz2`. Extracted Dec 24, 2026: ZIP, latitude, longitude, state; no other fields.
- These are single reference points for postal ZIP codes, not worksite or building coordinates and not driving
  distances. ConstructBid labels every distance computed from them as approximate ("about N miles between ZIP
  areas, straight line") and never treats one as verified eligibility.
