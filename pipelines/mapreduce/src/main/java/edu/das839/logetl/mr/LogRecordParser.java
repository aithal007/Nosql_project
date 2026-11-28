package edu.das839.logetl.mr;

import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Canonical record grammar of the project (identical to logetl/spec.py and to
 * the Pig, Hive and MongoDB pipelines).  Pure function, no Hadoop dependency.
 */
public final class LogRecordParser {

    /** Whole-line grammar. 9 groups: host, dd, Mon, yyyy, HH, mm:ss, request, status, bytes. */
    public static final String LINE_REGEX =
        "(?s)^(\\S+) \\S+ \\S+ \\[(\\d{2})/(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)/(\\d{4}):(\\d{2}):(\\d{2}:\\d{2}) [+-]\\d{4}\\] \"(.*)\" (\\d{3})(?: (\\d+|-))?\\z";

    /** Request grammar (always matches). 3 optional groups: method, path, protocol. */
    public static final String REQUEST_REGEX =
        "(?s)^\\s*(?:(\\S+)(?:\\s+(\\S+))?(?:.*?\\s(HTTP/\\d+\\.\\d+))?)?.*\\z";

    private static final Pattern LINE = Pattern.compile(LINE_REGEX);
    private static final Pattern REQUEST = Pattern.compile(REQUEST_REGEX);
    private static final Map<String, String> MONTH = new HashMap<>();
    static {
        String[] m = {"Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"};
        for (int i = 0; i < m.length; i++) {
            MONTH.put(m[i], String.format(Locale.ROOT, "%02d", i + 1));
        }
    }

    /** Field positions of the structured record (TSV columns after batch_id). */
    public static final int HOST = 0, TIMESTAMP = 1, LOG_DATE = 2, LOG_HOUR = 3, METHOD = 4,
            PATH = 5, PROTOCOL = 6, STATUS = 7, BYTES = 8, NUM_FIELDS = 9;

    private LogRecordParser() { }

    private static String nz(String s) {
        return (s == null || s.isEmpty()) ? null : s;
    }

    /**
     * Parse one raw record.
     * @return the 9 structured fields (NULL = absent) or {@code null} when the record is malformed
     */
    public static String[] parse(String line) {
        Matcher m = LINE.matcher(line);
        if (!m.matches()) {
            return null;
        }
        String logDate = m.group(4) + "-" + MONTH.get(m.group(3)) + "-" + m.group(2);
        String[] f = new String[NUM_FIELDS];
        f[HOST] = m.group(1);
        f[TIMESTAMP] = logDate + " " + m.group(5) + ":" + m.group(6);
        f[LOG_DATE] = logDate;
        f[LOG_HOUR] = Integer.toString(Integer.parseInt(m.group(5)));
        Matcher r = REQUEST.matcher(m.group(7));
        if (r.matches()) {
            f[METHOD] = nz(r.group(1));
            f[PATH] = nz(r.group(2));
            f[PROTOCOL] = nz(r.group(3));
        }
        f[STATUS] = Integer.toString(Integer.parseInt(m.group(8)));
        String b = m.group(9);
        f[BYTES] = (b == null || b.isEmpty() || b.equals("-")) ? "0" : Long.toString(Long.parseLong(b));
        return f;
    }

    /** Serialise as TSV; NULL becomes the empty string. */
    public static String toTsv(int batchId, String[] f) {
        StringBuilder sb = new StringBuilder(160).append(batchId);
        for (String v : f) {
            sb.append('\t');
            if (v != null) {
                sb.append(v);
            }
        }
        return sb.toString();
    }
}
