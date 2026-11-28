package edu.das839.logetl.mr;

import java.io.IOException;

import org.apache.hadoop.conf.Configuration;
import org.apache.hadoop.fs.Path;
import org.apache.hadoop.io.LongWritable;
import org.apache.hadoop.io.Text;
import org.apache.hadoop.mapreduce.Job;
import org.apache.hadoop.mapreduce.Mapper;
import org.apache.hadoop.mapreduce.Reducer;
import org.apache.hadoop.mapreduce.lib.input.FileInputFormat;
import org.apache.hadoop.mapreduce.lib.output.FileOutputFormat;
import org.apache.hadoop.mapreduce.lib.output.TextOutputFormat;

/**
 * Query 3 - Hourly Error Analysis.
 * Composite key (log_date, log_hour, host) -> (requests, error_requests) with a combiner.
 * Secondary sort groups by (log_date, log_hour); hosts arrive sorted, so the reducer counts
 * DISTINCT error hosts = hosts whose error_requests &gt; 0, in O(1) memory.
 * Error = status code in [400, 599].
 * Output TSV: log_date, log_hour, error_request_count, total_request_count, error_rate, distinct_error_hosts
 */
public final class HourlyErrorsJob {
    private HourlyErrorsJob() { }

    public static class Map extends Mapper<LongWritable, Text, Text, LongPairWritable> {
        private final Text key = new Text();
        private final LongPairWritable val = new LongPairWritable();

        @Override
        protected void map(LongWritable off, Text value, Context ctx) throws IOException, InterruptedException {
            String[] c = value.toString().split("\t", -1);
            int status = Integer.parseInt(c[1 + LogRecordParser.STATUS]);
            boolean error = status >= 400 && status <= 599;
            key.set(c[1 + LogRecordParser.LOG_DATE] + "\t" + c[1 + LogRecordParser.LOG_HOUR] + "\t"
                    + c[1 + LogRecordParser.HOST]);
            val.set(1L, error ? 1L : 0L);
            ctx.write(key, val);
        }
    }

    public static class Combine extends Reducer<Text, LongPairWritable, Text, LongPairWritable> {
        private final LongPairWritable sum = new LongPairWritable();

        @Override
        protected void reduce(Text k, Iterable<LongPairWritable> vals, Context ctx) throws IOException, InterruptedException {
            long n = 0, e = 0;
            for (LongPairWritable v : vals) {
                n += v.getA();
                e += v.getB();
            }
            sum.set(n, e);
            ctx.write(k, sum);
        }
    }

    public static class Reduce extends Reducer<Text, LongPairWritable, Text, Text> {
        private final Text outKey = new Text();
        private final Text outVal = new Text();

        @Override
        protected void reduce(Text key, Iterable<LongPairWritable> vals, Context ctx) throws IOException, InterruptedException {
            long total = 0, errors = 0, distinctErrorHosts = 0, hostErrors = 0;
            String group = CompositeKey.group(key);       // "log_date \t log_hour"
            String prevHost = null;
            for (LongPairWritable v : vals) {
                String host = CompositeKey.member(key);
                if (!host.equals(prevHost)) {
                    if (hostErrors > 0) {
                        distinctErrorHosts++;
                    }
                    hostErrors = 0;
                    prevHost = host;
                }
                total += v.getA();
                errors += v.getB();
                hostErrors += v.getB();
            }
            if (hostErrors > 0) {
                distinctErrorHosts++;
            }
            double rate = (double) errors / (double) total;
            outKey.set(group);
            outVal.set(errors + "\t" + total + "\t" + Double.toString(rate) + "\t" + distinctErrorHosts);
            ctx.write(outKey, outVal);
        }
    }

    public static Job create(Configuration conf, String inputs, String output) throws IOException {
        Job job = Job.getInstance(conf, "logetl-mr-q3-hourly-errors");
        job.setJarByClass(HourlyErrorsJob.class);
        job.setMapperClass(Map.class);
        job.setCombinerClass(Combine.class);
        job.setReducerClass(Reduce.class);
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
}
