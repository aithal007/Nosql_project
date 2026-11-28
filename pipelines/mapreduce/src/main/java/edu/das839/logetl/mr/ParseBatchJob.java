package edu.das839.logetl.mr;

import java.io.IOException;

import org.apache.hadoop.conf.Configuration;
import org.apache.hadoop.fs.Path;
import org.apache.hadoop.io.LongWritable;
import org.apache.hadoop.io.NullWritable;
import org.apache.hadoop.io.Text;
import org.apache.hadoop.mapreduce.Job;
import org.apache.hadoop.mapreduce.Mapper;
import org.apache.hadoop.mapreduce.lib.input.FileInputFormat;
import org.apache.hadoop.mapreduce.lib.input.TextInputFormat;
import org.apache.hadoop.mapreduce.lib.output.FileOutputFormat;
import org.apache.hadoop.mapreduce.lib.output.LazyOutputFormat;
import org.apache.hadoop.mapreduce.lib.output.MultipleOutputs;
import org.apache.hadoop.mapreduce.lib.output.TextOutputFormat;

/**
 * ETL for ONE batch (map-only job): parse + clean + transform every raw record.
 * <ul>
 *   <li>valid records  -> {@code <out>/parsed/part-m-*}    (TSV: batch_id + 9 structured fields)</li>
 *   <li>malformed      -> {@code <out>/malformed/part-m-*} (raw line, byte-exact; never dropped)</li>
 *   <li>counters TOTAL / VALID / MALFORMED</li>
 * </ul>
 */
public final class ParseBatchJob {
    public enum Records { TOTAL, VALID, MALFORMED }

    private ParseBatchJob() { }

    public static class ParseMapper extends Mapper<LongWritable, Text, NullWritable, Text> {
        private MultipleOutputs<NullWritable, Text> out;
        private int batchId;
        private final Text record = new Text();

        @Override
        protected void setup(Context ctx) {
            out = new MultipleOutputs<>(ctx);
            batchId = ctx.getConfiguration().getInt("logetl.batch.id", -1);
        }

        @Override
        protected void map(LongWritable offset, Text line, Context ctx) throws IOException, InterruptedException {
            ctx.getCounter(Records.TOTAL).increment(1);
            String[] f = LogRecordParser.parse(line.toString());
            if (f == null) {
                ctx.getCounter(Records.MALFORMED).increment(1);
                out.write("malformed", NullWritable.get(), line, "malformed/part");
            } else {
                ctx.getCounter(Records.VALID).increment(1);
                record.set(LogRecordParser.toTsv(batchId, f));
                out.write("parsed", NullWritable.get(), record, "parsed/part");
            }
        }

        @Override
        protected void cleanup(Context ctx) throws IOException, InterruptedException {
            out.close();
        }
    }

    public static Job create(Configuration conf, String input, String output, int batchId) throws IOException {
        conf.setInt("logetl.batch.id", batchId);
        Job job = Job.getInstance(conf, "logetl-mr-etl-batch-" + batchId);
        job.setJarByClass(ParseBatchJob.class);
        job.setMapperClass(ParseMapper.class);
        job.setNumReduceTasks(0);
        job.setInputFormatClass(TextInputFormat.class);
        job.setOutputKeyClass(NullWritable.class);
        job.setOutputValueClass(Text.class);
        LazyOutputFormat.setOutputFormatClass(job, TextOutputFormat.class);
        MultipleOutputs.addNamedOutput(job, "parsed", TextOutputFormat.class, NullWritable.class, Text.class);
        MultipleOutputs.addNamedOutput(job, "malformed", TextOutputFormat.class, NullWritable.class, Text.class);
        FileInputFormat.addInputPath(job, new Path(input));
        FileOutputFormat.setOutputPath(job, new Path(output));
        return job;
    }
}
