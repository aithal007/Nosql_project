"""
Canonical problem specification shared by every pipeline.

This module is the single source of truth for
  * the record grammar (two regular expressions),
  * the derived-field rules,
  * the three mandatory queries and their output schemas.

Each execution technology embeds *exactly* these regular expressions in its own
language (Pig Latin, HiveQL, Java, MongoDB aggregation JSON).  The unit test
``tests/test_spec_consistency.py`` extracts the regex literals from every
pipeline script and asserts they are byte-identical to the strings below, so the
four implementations can never silently drift apart.

Regex dialect: the common subset of java.util.regex (Pig, Hive, MapReduce) and
PCRE (MongoDB).  ``(?s)`` (dot matches everything) and ``\\z`` (absolute end of
input) are used so that both engines give identical results even for lines that
contain control characters or Unicode line separators.  ``\\s``/``\\d``/``\\S`` are
ASCII classes in both engines.
"""
from __future__ import annotations

PIPELINES = ("pig", "mapreduce", "mongodb", "hive")
PIPELINE_LABELS = {
    "pig": "Apache Pig",
    "mapreduce": "Hadoop MapReduce (Java)",
    "mongodb": "MongoDB (aggregation framework)",
    "hive": "Apache Hive (HiveQL on MapReduce)",
}

# ---------------------------------------------------------------------------
# Record grammar
# ---------------------------------------------------------------------------
# A log record is VALID iff the whole line matches LINE_REGEX.  Otherwise it is
# MALFORMED: it is counted, stored with its raw text, and excluded from queries.
#
#   group 1  host
#   group 2  day   (dd)                 \
#   group 3  month (Jan..Dec)            |  timestamp  [dd/Mon/yyyy:HH:mm:ss zone]
#   group 4  year  (yyyy)                |  (local server time, zone is validated
#   group 5  hour  (HH)                  |   but not used: every record is -0400)
#   group 6  minute:second (mm:ss)      /
#   group 7  request string (between the outer double quotes, may contain quotes)
#   group 8  HTTP status code (3 digits)
#   group 9  bytes ("-", digits, or absent)
LINE_REGEX = (
    r'(?s)^(\S+) \S+ \S+ \[(\d{2})/(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)/'
    r'(\d{4}):(\d{2}):(\d{2}:\d{2}) [+-]\d{4}\] "(.*)" (\d{3})(?: (\d+|-))?\z'
)

# The request string is parsed further, "wherever present":
#   group 1  http_method      = first whitespace-delimited token
#   group 2  resource_path    = second whitespace-delimited token
#   group 3  protocol_version = first later token that starts with HTTP/<d>.<d>
#                               (only the HTTP/<d>.<d> prefix is kept)
# This pattern matches EVERY string (all groups are optional), so a missing
# part simply yields a non-participating group -> NULL.  The record itself
# stays VALID (e.g. HTTP/0.9 style "GET /ksc.html" has no protocol).
REQUEST_REGEX = r'(?s)^\s*(?:(\S+)(?:\s+(\S+))?(?:.*?\s(HTTP/\d+\.\d+))?)?.*\z'

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

# Derived fields (identical in every pipeline)
#   timestamp         = 'yyyy-MM-dd HH:mm:ss' (local time as recorded)
#   log_date          = 'yyyy-MM-dd'
#   log_hour          = int(HH)                      0..23
#   status_code       = int(status)
#   bytes_transferred = 0 if bytes is '-' or absent, else int(bytes)
#   http_method / resource_path / protocol_version : NULL when absent (or empty)
STRUCTURED_FIELDS = (
    "host", "timestamp", "log_date", "log_hour", "http_method",
    "resource_path", "protocol_version", "status_code", "bytes_transferred",
)

ERROR_STATUS_MIN = 400
ERROR_STATUS_MAX = 599
TOP_N = 20

# ---------------------------------------------------------------------------
# Mandatory queries (output schemas are fixed by the project statement)
# ---------------------------------------------------------------------------
QUERIES = {
    "Q1": {
        "name": "Daily Traffic Summary",
        "table": "q1_daily_traffic",
        "columns": ("log_date", "status_code", "request_count", "total_bytes"),
        "definition": "For each log_date and status_code: number of requests and total bytes.",
    },
    "Q2": {
        "name": "Top Requested Resources",
        "table": "q2_top_resources",
        "columns": ("resource_path", "request_count", "total_bytes", "distinct_host_count"),
        "definition": ("Top 20 resource paths by request count (ties broken by resource_path "
                       "ascending); with total bytes and number of distinct hosts. Records "
                       "without a resource path are not ranked."),
    },
    "Q3": {
        "name": "Hourly Error Analysis",
        "table": "q3_hourly_errors",
        "columns": ("log_date", "log_hour", "error_request_count", "total_request_count",
                    "error_rate", "distinct_error_hosts"),
        "definition": ("For each log_date and log_hour: requests with status 400-599, all "
                       "requests, error_rate = errors/total, distinct hosts with >=1 error."),
    },
}
QUERY_IDS = tuple(QUERIES)


def python_regex(pattern: str) -> str:
    """Translate the canonical (Java/PCRE) pattern to Python's ``re`` dialect.

    Only used by the independent test oracle; Python's ``re`` spells the
    absolute end-of-input anchor ``\\Z`` (Java/PCRE: ``\\z``)."""
    return pattern.replace(r"\z", r"\Z")
