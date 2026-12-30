// Export bounded structure and union types that Ghidra holds for an authorized program.
// @category ReverseForge
import ghidra.app.script.GhidraScript;
import ghidra.program.model.data.BitFieldDataType;
import ghidra.program.model.data.Composite;
import ghidra.program.model.data.DataType;
import ghidra.program.model.data.DataTypeComponent;
import ghidra.program.model.data.Enum;
import ghidra.program.model.data.FunctionDefinition;
import ghidra.program.model.data.SourceArchive;
import ghidra.program.model.data.TypeDef;
import ghidra.program.model.data.Union;
import java.io.BufferedWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Iterator;

public class RFTypes extends GhidraScript {
    private static final int FIELD_CAP = 1024;
    private String json(String s, int cap) {
        if (s == null) return "null";
        StringBuilder b = new StringBuilder("\"");
        for (char c : s.substring(0, Math.min(s.length(), cap)).toCharArray()) {
            if (c == '"' || c == '\\') b.append('\\').append(c);
            else if (c < 32) b.append(String.format("\\u%04x", (int)c));
            else b.append(c);
        }
        return b.append('"').toString();
    }
    private String composite(DataType t) {
        for (int i = 0; i < 32 && t instanceof TypeDef; i++) t = ((TypeDef)t).getBaseDataType();
        return t instanceof Composite ? t.getPathName() : null;
    }
    private String fields(Composite c) {
        StringBuilder b = new StringBuilder("[");
        int n = 0;
        for (DataTypeComponent f : c.getDefinedComponents()) {
            if (f.isZeroBitFieldComponent()) continue;
            if (n >= FIELD_CAP) break;
            if (n++ > 0) b.append(",");
            String name = f.getFieldName();
            DataType t = f.getDataType();
            b.append("{\"name\":").append(json(name == null || name.isEmpty() ? f.getDefaultFieldName() : name, 256))
                .append(",\"default_name\":").append(name == null || name.isEmpty() || f.isDefaultFieldName(name))
                .append(",\"offset\":").append(f.getOffset()).append(",\"size\":").append(f.getLength())
                .append(",\"type\":").append(json(t.getDisplayName(), 256));
            if (f.isBitFieldComponent()) {
                BitFieldDataType bits = (BitFieldDataType)t;
                b.append(",\"bit_size\":").append(bits.getBitSize()).append(",\"bit_offset\":").append(bits.getBitOffset());
            }
            else b.append(",\"composite\":").append(json(composite(t), 512));
            b.append("}");
        }
        return b.append("],\"fields_total\":").append(c.getNumDefinedComponents()).toString();
    }
    @Override protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length != 2) throw new IllegalArgumentException("output JSONL and max types required");
        int cap = Integer.parseInt(args[1]);
        try (BufferedWriter w = Files.newBufferedWriter(Path.of(args[0]), StandardCharsets.UTF_8)) {
            w.write("{\"record\":\"program\",\"pointer_size\":" + currentProgram.getDefaultPointerSize()
                + ",\"big_endian\":" + currentProgram.getLanguage().isBigEndian()
                + ",\"processor\":" + json(currentProgram.getLanguage().getProcessor().toString(), 64) + "}");
            w.newLine();
            Iterator<Composite> all = currentProgram.getDataTypeManager().getAllComposites();
            int n = 0;
            while (all.hasNext() && n < cap && !monitor.isCancelled()) {
                Composite c = all.next(); n++;
                SourceArchive from = c.getSourceArchive();
                w.write("{\"record\":" + json(c instanceof Union ? "union" : "struct", 16) + ",\"name\":" + json(c.getName(), 512)
                    + ",\"path\":" + json(c.getPathName(), 512) + ",\"archive\":" + json(from == null ? null : from.getName(), 256)
                    + ",\"size\":" + (c.isZeroLength() ? 0 : c.getLength()) + ",\"undefined\":" + c.isNotYetDefined() + ",\"fields\":" + fields(c) + "}");
                w.newLine();
            }
            // Other names that the pseudo-C uses: typedefs, enumerations and types of functions.
            Iterator<DataType> every = currentProgram.getDataTypeManager().getAllDataTypes(); int names = 0;
            while (every.hasNext() && names < 20 * cap && !monitor.isCancelled()) {
                DataType t = every.next(); String row = null;
                if (t instanceof TypeDef) row = "{\"record\":\"typedef\",\"name\":" + json(t.getName(), 512) + ",\"of\":" + json(((TypeDef)t).getDataType().getDisplayName(), 512) + "}";
                else if (t instanceof FunctionDefinition) row = "{\"record\":\"function_type\",\"name\":" + json(t.getName(), 512) + "}";
                else if (t instanceof Enum) {
                    StringBuilder b = new StringBuilder("{\"record\":\"enum\",\"name\":" + json(t.getName(), 512) + ",\"size\":" + t.getLength() + ",\"values\":["); int k = 0;
                    for (String v : ((Enum)t).getNames()) { if (k >= FIELD_CAP) break; b.append(k++ > 0 ? "," : "").append("[").append(json(v, 256)).append(",").append(((Enum)t).getValue(v)).append("]"); }
                    row = b.append("]}").toString();
                }
                if (row != null) { names++; w.write(row); w.newLine(); }
            }
            w.write("{\"record\":\"end\",\"types\":" + n + ",\"names\":" + names + ",\"complete\":" + !all.hasNext() + "}");
            w.newLine();
        }
    }
}
