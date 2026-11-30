# setup/: install, configure, start and stop the stack

Tested on Windows 11 + WSL2 Ubuntu 22.04 (single node). Run from the project folder inside Ubuntu.

| order | script | run as | what it does |
|---|---|---|---|
| 1 | `install_system_packages.sh` | root (`sudo bash …`) | Java 8, PostgreSQL 14, Python venv tooling |
| 2 | `install_bigdata_stack.sh` | your user | downloads (≈ 1.3 GB, checksums verified) and configures Hadoop 3.3.6, Hive 3.1.3, Pig 0.17, MongoDB 8.0; formats HDFS; initialises the Hive metastore; creates the Python venv. Idempotent |
| 3 | `setup_postgres.sh` | root | role and database `logetl`, applies `sql/schema.sql` |
| 4 | `download_dataset.sh` | your user | only needed if `data/raw/*.gz` is missing: downloads the two official files and checks their SHA-256 |
| – | `load_stored_runs.sh` | your user | optional: loads our stored runs into an empty database, for the Results and Compare pages |
| – | `start_services.sh [all\|hadoop\|mongodb]` | your user | starts HDFS, YARN, JobHistory and MongoDB (PostgreSQL runs as a system service) |
| – | `status_services.sh` | your user | which daemons are running |
| – | `stop_services.sh [all\|hadoop\|mongodb]` | your user | stops them |
| – | `env.sh` | `source setup/env.sh` | environment for the tool and the stack (paths, pinned versions, connection URLs) |

`conf/` holds the configuration files the installer copies into place: `hadoop/` (core, hdfs, mapred,
yarn site files), `hive/hive-site.xml`, `mongodb/mongod.conf` (1 GB WiredTiger cache).

Web UIs once started: HDFS <http://localhost:9870>, YARN <http://localhost:8088>, LogETL <http://localhost:8501>.
