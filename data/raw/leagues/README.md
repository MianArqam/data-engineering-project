# Domestic league CSVs (Premier League, La Liga, Ligue 1)

## Source

Season files are downloaded programmatically from **[football-data.co.uk](https://www.football-data.co.uk)** (match results, basic stats, betting odds columns — see each file’s notes on the site).

- **England / Premier League** — division code `E0` in files.
- **Spain / La Liga** — division code `SP1`.
- **France / Ligue 1** — division code `F1`.

## Obtaining data

Run from repo root:

```bash
python scripts/download_raw_data.py
```

The script fetches several recent seasons into this folder. Rows easily exceed the coursework **10,000+ records** requirement when combined across leagues and seasons.

## Terms

Use the data in line with the guidance and attributions published on **football-data.co.uk** pages (betting data / research use).
