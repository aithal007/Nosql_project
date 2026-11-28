package edu.das839.logetl.mr;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.TreeSet;

import org.apache.hadoop.conf.Configuration;
import org.apache.hadoop.fs.Path;
import org.apache.hadoop.io.LongWritable;
import org.apache.hadoop.io.NullWritable;
import org.apache.hadoop.io.Text;
import org.apache.hadoop.mapreduce.Job;
import org.apache.hadoop.mapreduce.Mapper;
import org.apache.hadoop.mapreduce.Reducer;
import org.apache.hadoop.mapreduce.lib.input.FileInputFormat;
import org.apache.hadoop.mapreduce.lib.output.FileOutputFormat;
import org.apache.hadoop.mapreduce.lib.output.TextOutputFormat;

/**
 * Query 2 - Top Requested Resources (two chained jobs).
 * <ol>
 *  <li><b>aggregate</b>: composite key (resource_path, host) with a combiner; secondary sort
 *      groups by path so the reducer gets each path's hosts sorted and counts DISTINCT hosts
 *      by detecting host changes (no in-memory set).  Output: path, count, bytes, distinct_hosts.</li>
 *  <li><b>top-k</b>: every mapper keeps a local top-20, one reducer merges them into the global
 *      top-20 ordered by request_count DESC, resource_path ASC (byte order).</li>
 * </ol>
 * Records without a resource path are not ranked.
 */
public final class TopResourcesJob {
    public static final int TOP_N = 20;

    private TopResourcesJob() { }

    // ------------------------------------------------------------ job 1
    public static class AggMap extends Mapper<LongWritable, Text, Text, LongPairWritable> {
        private final Text key = new Text();
        private final LongPairWritable val = new LongPairWritable();

        @Override
        protected void map(LongWritable off, Text value, Context ctx) throws IOException, InterruptedException {
            String[] c = value.toString().split("\t", -1);
            String path = c[1 + LogRecordParser.PATH];
            if (path.isEmpty()) {
                return;                                   // NULL resource path
            }
            key.set(path + "\t" + c[1 + LogRecordParser.HOST]);
            val.set(1L, Long.parseLong(c[1 + LogRecordParser.BYTES]));
            ctx.write(key, val);
        }
    }

    /** Sums (count, bytes) per (path, host) - safe as a combiner. */
    public static class AggCombine extends Reducer<Text, LongPairWritable, Text, LongPairWritable> {
        private final LongPairWritable sum = new LongPairWritable();

        @Override
        protected void reduce(Text k, Iterable<LongPairWritable> vals, Context ctx) throws IOException, InterruptedException {
            long n = 0, b = 0;
            for (LongPairWritable v : vals) {
                n += v.getA();
                b += v.getB();
            }
            sum.set(n, b);
            ctx.write(k, sum);
        }
    }

    /** One call per resource path; hosts arrive sorted, so distinct = number of host changes. */
    public static class AggReduce extends Reducer<Text, LongPairWritable, Text, Text> {
        private final Text outKey = new Text();
        private final Text outVal = new Text();

        @Override
        protected void reduce(Text key, Iterable<LongPairWritable> vals, Context ctx) throws IOException, InterruptedException {
            long n = 0, b = 0, distinct = 0;
            String prevHost = null;
            String path = CompositeKey.group(key);
            for (LongPairWritable v : vals) {           // 'key' is advanced by Hadoop on each value
                String host = CompositeKey.member(key);
                if (!host.equals(prevHost)) {
                    distinct++;
                    prevHost = host;
                }
                n += v.getA();
                b += v.getB();
            }
            outKey.set(path);
            outVal.set(n + "\t" + b + "\t" + distinct);
            ctx.write(outKey, outVal);
        }
    }

    // ------------------------------------------------------------ job 2 (top-k)
    static final class Row {
        final String line;
        final Text path;
        final long count;

        Row(String line) {
            this.line = line;
            String[] c = line.split("\t", -1);
            this.path = new Text(c[0]);
            this.count = Long.parseLong(c[1]);
        }
    }

    /** request_count DESC, then resource_path ASC (UTF-8 byte order). */
    static final Comparator<Row> ORDER = (x, y) -> {
        int c = Long.compare(y.count, x.count);
        return c != 0 ? c : x.path.compareTo(y.path);
    };

    static void offer(TreeSet<Row> top, Row r) {
        top.add(r);
        if (top.size() > TOP_N) {
            top.pollLast();
        }
    }

    public static class TopMap extends Mapper<LongWritable, Text, NullWritable, Text> {
        private final TreeSet<Row> top = new TreeSet<>(ORDER);

        @Override
        protected void map(LongWritable off, Text value, Context ctx) {
            offer(top, new Row(value.toString()));
        }

        @Override
        protected void cleanup(Context ctx) throws IOException, InterruptedException {
            for (Row r : top) {
                ctx.write(NullWritable.get(), new Text(r.line));
            }
        }
    }

    public static class TopReduce extends Reducer<NullWritable, Text, NullWritable, Text> {
        @Override
        protected void reduce(NullWritable k, Iterable<Text> vals, Context ctx) throws IOException, InterruptedException {
            TreeSet<Row> top = new TreeSet<>(ORDER);
            for (Text v : vals) {
                offer(top, new Row(v.toString()));
            }
            List<Row> ordered = new ArrayList<>(top);
            for (Row r : ordered) {
                ctx.write(NullWritable.get(), new Text(r.line));
            }
        }
    }

    public static Job createAggregate(Configuration conf, String inputs, String output) throws IOException {
        Job job = Job.getInstance(conf, "logetl-mr-q2a-resource-aggregate");
        job.setJarByClass(TopResourcesJob.class);
        job.setMapperClass(AggMap.class);
        job.setCombinerClass(AggCombine.class);
        job.setReducerClass(AggReduce.class);
        job.setPartitionerClass(CompositeKey.GroupPartitioner.class);
        job.setGroupingComparatorClass(CompositeKey.GroupComparator.class);
        job.setMapOutputKeyClass(Text.class);
        job.setMapOutputValueClass(LongPairWritable.class);
        job.setOutputKeyClass(Text.class);
        job.setOutputValueClass(Text.class);
        job.setOutputFormatClass(TextOutputFormat.class);
        job.setNumReduceTasks(2);
        FileInputFormat.addInputPaths(job, inputs);
        FileOutputFormat.setOutputPath(job, new Path(output));
        return job;
    }

    public static Job createTopK(Configuration conf, String input, String output) throws IOException {
        Job job = Job.getInstance(conf, "logetl-mr-q2b-top20");
        job.setJarByClass(TopResourcesJob.class);
        job.setMapperClass(TopMap.class);
        job.setReducerClass(TopReduce.class);
        job.setMapOutputKeyClass(NullWritable.class);
        job.setMapOutputValueClass(Text.class);
        job.setOutputKeyClass(NullWritable.class);
        job.setOutputValueClass(Text.class);
        job.setOutputFormatClass(TextOutputFormat.class);
        job.setNumReduceTasks(1);
        FileInputFormat.addInputPath(job, new Path(input));
        FileOutputFormat.setOutputPath(job, new Path(output));
        return job;
    }
}
