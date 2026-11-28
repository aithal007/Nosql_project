# Raw input data

The tool reads the two **official** NASA HTTP trace files from the Internet Traffic Archive,
exactly as published (the `.gz` files are decompressed on the fly by the tool):

| file | size (bytes) | SHA-256 | records |
|---|---|---|---|
| `NASA_access_log_Jul95.gz` | 20,676,672 | `199109ed0f273e095da6ccd5fc9dc4cd8bb58daa06d62135e62090fea9d27488` | 1,891,715 |
| `NASA_access_log_Aug95.gz` | 16,633,316 | `14995aed0ba4558ab832613ebea9a3ef2d87cb4297fc67f5694e0032bbb6b788` | 1,569,898 |

Both files are **committed in this folder**, unchanged, so a clone is ready to run. To check them, or to
fetch them again if they are missing:

```bash
sha256sum data/raw/*.gz           # must match the table above
bash setup/download_dataset.sh    # downloads only missing files, then verifies both
```

Source: <https://ita.ee.lbl.gov/html/contrib/NASA-HTTP.html>. No cleaning, filtering or
conversion is applied outside the selected pipeline.
