package edu.das839.logetl.mr;

import org.apache.hadoop.io.Text;
import org.apache.hadoop.io.WritableComparable;
import org.apache.hadoop.io.WritableComparator;
import org.apache.hadoop.mapreduce.Partitioner;

/**
 * Secondary-sort support for composite keys of the form {@code "<group>\t<member>"}
 * (e.g. {@code "<resource_path>\t<host>"}).  The shuffle sorts the full key, so
 * all members of one group reach the reducer contiguously and sorted, which lets
 * the reducer count DISTINCT members in O(1) memory without a HashSet.
 * The group part is everything before the LAST tab (the member never contains a tab).
 */
public final class CompositeKey {
    private CompositeKey() { }

    static int groupLength(Text t) {
        byte[] b = t.getBytes();
        for (int i = t.getLength() - 1; i >= 0; i--) {
            if (b[i] == '\t') {
                return i;
            }
        }
        return t.getLength();
    }

    static String member(Text t) {
        int g = groupLength(t);
        return g >= t.getLength() ? "" : new String(t.getBytes(), g + 1, t.getLength() - g - 1,
                java.nio.charset.StandardCharsets.UTF_8);
    }

    static String group(Text t) {
        return new String(t.getBytes(), 0, groupLength(t), java.nio.charset.StandardCharsets.UTF_8);
    }

    /** Route every member of a group to the same reducer. */
    public static class GroupPartitioner<V> extends Partitioner<Text, V> {
        @Override
        public int getPartition(Text key, V value, int numPartitions) {
            int h = WritableComparator.hashBytes(key.getBytes(), groupLength(key));
            return (h & Integer.MAX_VALUE) % numPartitions;
        }
    }

    /** One reduce() call per group (members arrive in sorted order inside the call). */
    public static class GroupComparator extends WritableComparator {
        public GroupComparator() {
            super(Text.class, true);
        }

        @Override
        @SuppressWarnings("rawtypes")
        public int compare(WritableComparable a, WritableComparable b) {
            Text x = (Text) a;
            Text y = (Text) b;
            return compareBytes(x.getBytes(), 0, groupLength(x), y.getBytes(), 0, groupLength(y));
        }
    }
}
