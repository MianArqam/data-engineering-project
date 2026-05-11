# UEFA Champions League historical data

## Recommended source (batch)

Use the Kaggle dataset **[Champions League Dataset 1955–2023](https://www.kaggle.com/datasets/fardifaalam170041060/champions-league-dataset-1955-2023)**.

1. Download the dataset zip from Kaggle (requires a free Kaggle account / API key for automation).
2. Extract CSV(s) into **`data/raw/ucl/`**.
3. Adjust `scripts/sample_ucl_wide_to_long.py` paths if filenames differ, or ensure the main file is named **`ucl_kaggle_raw.csv`** after you place it here.

## Bundled sample (demo / CI without Kaggle)

If you do not have network or Kaggle credentials on a machine, `scripts/download_raw_data.py` writes **`ucl_sample.csv`**: a **synthetic** UEFA-style schedule used only to prove the pipeline joins; replace with real Kaggle extracts for the final submission.

## UEFA.com

Official statistics pages (e.g. [UEFA Champions League stats](https://www.uefa.com/uefachampionsleague/statistics/)) are useful for narrative comparison but are **not** used as primary machine-readable ingestion here.

## License

Always record the **Kaggle dataset license** shown on the dataset page inside your final PDF report.
