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
 * Query 1 - Daily Traffic Summary.
 * key (log_date, status_code) -> (request_count, total_bytes).  Fully algebraic, so a
 * combiner pre-aggregates on the map side.
 * Output TSV: log_date, status_code, request_count, total_bytes
 */
public final class DailyTrafficJob {
    private DailyTrafficJob() { }

    public static class Map extends Mapper<LongWritable, Text, Text, LongPairWritable> {
        private final Text key = new Text();
        private final LongPairWritable one = new LongPairWritable();

        @Override
        protected void map(LongWritable off, Text value, Context ctx) throws IOException, InterruptedException {
            String[] c = value.toString().split("\t", -1);       // batch_id + 9 fields
            key.set(c[1 + LogRecordParser.LOG_DATE] + "\t" + c[1 + LogRecordParser.STATUS]);
            one.set(1L, Long.parseLong(c[1 + LogRecordParser.BYTES]));
            ctx.write(key, one);
        }
    }

    public static class Combine extends Reducer<Text, LongPairWritable, Text, LongPairWritable> {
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

    public static class Reduce extends Reducer<Text, LongPairWritable, Text, Text> {
        private final Text out = new Text();

        @Override
        protected void reduce(Text k, Iterable<LongPairWritable> vals, Context ctx) throws IOException, InterruptedException {
            long n = 0, b = 0;
            for (LongPairWritable v : vals) {
                n += v.getA();
                b += v.getB();
            }
            out.set(n + "\t" + b);
            ctx.write(k, out);
        }
    }

    public static Job create(Configuration conf, String inputs, String output) throws IOException {
        Job job = Job.getInstance(conf, "logetl-mr-q1-daily-traffic");
        job.setJarByClass(DailyTrafficJob.class);
        job.setMapperClass(Map.class);
        job.setCombinerClass(Combine.class);
        job.setReducerClass(Reduce.class);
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
