# LogETL submission archive

DAS 839 NoSQL Systems · Phase 2 · Groups 4 and 29

Open the [final report](docs/report/LogETL_Report.pdf) for the design, experiments, and conclusions. The
[team repository](https://github.com/aithal007/Nosql_project) contains the same project files as this archive,
and the [Google Drive folder](https://drive.google.com/drive/folders/1kFOIUJUfrCM5rXtzt4jeIzMD_OBmlEtT?usp=drive_link)
is the submission folder.
The video is submitted separately. The slides and speaker script are included here.

## Find the files

- [README.md](README.md) explains the problem, the four engines, and the main results.
- [docs/report/](docs/report/) contains the final PDF, its LaTeX source, and the script that generates its numbers.
- [docs/presentation/](docs/presentation/) contains the slide deck, speaker script, and demo guide.
- [pipelines/](pipelines/) contains the Pig, MapReduce, Hive, and MongoDB implementations. [logetl/](logetl/)
  runs the selected engine, and [ui/](ui/) contains the web interface.
- [sql/schema.sql](sql/schema.sql) defines the PostgreSQL tables. [logetl/results.py](logetl/results.py) validates
  result rows, and [logetl/db.py](logetl/db.py) loads them.
- [results/](results/) contains the experiment summary, charts, sample query outputs, and a PostgreSQL dump.
- [data/raw/](data/raw/) contains both original NASA log archives and their SHA-256 checksums.
- [tests/](tests/) contains unit tests, the edge-case fixture, and the independent test oracle.

## Run from the archive

Extract the ZIP. In an Ubuntu or WSL terminal, enter the extracted LogETL directory. Follow the
[quick start](README.md#quick-start) starting at the first setup command. The dataset is already included.
Once all four engines show READY, run the self-test or open the web UI.

~~~bash
./logetl.sh selftest
bash ui/run_ui.sh
~~~

To inspect the supplied results without running the engines, open the [experiment summary](results/RESULTS.md)
and [sample outputs](results/sample_outputs/). For the requirements checklist and instructions to rebuild the
reports, figures, or archive, see [SUBMISSION.md](SUBMISSION.md).
