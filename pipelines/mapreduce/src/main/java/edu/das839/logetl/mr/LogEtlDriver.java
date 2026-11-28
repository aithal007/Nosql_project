package edu.das839.logetl.mr;

import org.apache.hadoop.conf.Configuration;
import org.apache.hadoop.conf.Configured;
import org.apache.hadoop.fs.FileSystem;
import org.apache.hadoop.fs.Path;
import org.apache.hadoop.mapreduce.Counters;
import org.apache.hadoop.mapreduce.Job;
import org.apache.hadoop.util.Tool;
import org.apache.hadoop.util.ToolRunner;

import java.util.Locale;

/**
 * Entry point used by the LogETL controller:
 * <pre>
 *   hadoop jar logetl-mr.jar edu.das839.logetl.mr.LogEtlDriver parse &lt;rawDir&gt; &lt;outDir&gt; &lt;batchId&gt;
 *   hadoop jar logetl-mr.jar edu.das839.logetl.mr.LogEtlDriver q1 &lt;outDir&gt; &lt;parsedDirs(csv)&gt;
 *   hadoop jar logetl-mr.jar edu.das839.logetl.mr.LogEtlDriver q2 &lt;outDir&gt; &lt;tmpDir&gt; &lt;parsedDirs(csv)&gt;
 *   hadoop jar logetl-mr.jar edu.das839.logetl.mr.LogEtlDriver q3 &lt;outDir&gt; &lt;parsedDirs(csv)&gt;
 * </pre>
 * Prints one machine-readable line: {@code LOGETL_RESULT {json}}.
 */
public class LogEtlDriver extends Configured implements Tool {

    private static boolean runJob(Job job) throws Exception {
        boolean ok = job.waitForCompletion(false);
        if (!ok) {
            System.err.println("job failed: " + job.getJobName() + " " + job.getStatus().getFailureInfo());
        }
        return ok;
    }

    private void clean(String dir) throws Exception {
        Path p = new Path(dir);
        FileSystem fs = p.getFileSystem(getConf());
        if (fs.exists(p)) {
            fs.delete(p, true);
        }
    }

    @Override
    public int run(String[] args) throws Exception {
        if (args.length < 1) {
            System.err.println("usage: LogEtlDriver parse|q1|q2|q3 ...");
            return 2;
        }
        Configuration conf = getConf();
        long t0 = System.nanoTime();
        String cmd = args[0];
        String json;
        switch (cmd) {
            case "parse": {
                clean(args[2]);
                Job job = ParseBatchJob.create(conf, args[1], args[2], Integer.parseInt(args[3]));
                if (!runJob(job)) {
                    return 1;
                }
                Counters c = job.getCounters();
                json = String.format(Locale.ROOT, "{\"job\":\"parse\",\"total\":%d,\"valid\":%d,\"malformed\":%d",
                        c.findCounter(ParseBatchJob.Records.TOTAL).getValue(),
                        c.findCounter(ParseBatchJob.Records.VALID).getValue(),
                        c.findCounter(ParseBatchJob.Records.MALFORMED).getValue());
                break;
            }
            case "q1": {
                clean(args[1]);
                if (!runJob(DailyTrafficJob.create(conf, args[2], args[1]))) {
                    return 1;
                }
                json = "{\"job\":\"q1\"";
                break;
            }
            case "q2": {
                clean(args[1]);
                clean(args[2]);
                if (!runJob(TopResourcesJob.createAggregate(conf, args[3], args[2]))) {
                    return 1;
                }
                if (!runJob(TopResourcesJob.createTopK(new Configuration(conf), args[2], args[1]))) {
                    return 1;
                }
                json = "{\"job\":\"q2\"";
                break;
            }
            case "q3": {
                clean(args[1]);
                if (!runJob(HourlyErrorsJob.create(conf, args[2], args[1]))) {
                    return 1;
                }
                json = "{\"job\":\"q3\"";
                break;
            }
            default:
                System.err.println("unknown command " + cmd);
                return 2;
        }
        double secs = (System.nanoTime() - t0) / 1e9;
        System.out.println("LOGETL_RESULT " + json + String.format(Locale.ROOT, ",\"seconds\":%.3f}", secs));
        return 0;
    }

    public static void main(String[] args) throws Exception {
        System.exit(ToolRunner.run(new Configuration(), new LogEtlDriver(), args));
    }
}
