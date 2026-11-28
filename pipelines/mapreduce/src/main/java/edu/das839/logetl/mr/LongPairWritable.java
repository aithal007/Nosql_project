package edu.das839.logetl.mr;

import java.io.DataInput;
import java.io.DataOutput;
import java.io.IOException;

import org.apache.hadoop.io.Writable;

/** Two longs (e.g. request count + bytes, or total + errors). Mergeable by addition. */
public class LongPairWritable implements Writable {
    private long a;
    private long b;

    public LongPairWritable() { }

    public LongPairWritable(long a, long b) {
        this.a = a;
        this.b = b;
    }

    public void set(long a, long b) {
        this.a = a;
        this.b = b;
    }

    public long getA() { return a; }

    public long getB() { return b; }

    @Override
    public void write(DataOutput out) throws IOException {
        out.writeLong(a);
        out.writeLong(b);
    }

    @Override
    public void readFields(DataInput in) throws IOException {
        a = in.readLong();
        b = in.readLong();
    }

    @Override
    public String toString() {
        return a + "\t" + b;
    }
}
