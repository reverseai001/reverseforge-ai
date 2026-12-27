// Export bounded decompiler output for authorized binaries only.
// @category ReverseForge
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.charset.StandardCharsets;
import java.io.BufferedWriter;

public class RFExport extends GhidraScript {
    private String json(String s) {
        StringBuilder b = new StringBuilder("\"");
        if (s != null) for (char c : s.toCharArray()) {
            if (c == '"' || c == '\\') b.append('\\').append(c);
            else if (c < 32) b.append(String.format("\\u%04x", (int)c));
            else b.append(c);
        }
        return b.append('"').toString();
    }
    @Override protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length != 2) throw new IllegalArgumentException("output JSONL and max functions required");
        int cap = Integer.parseInt(args[1]);
        DecompInterface decomp = new DecompInterface();
        try (BufferedWriter w = Files.newBufferedWriter(Path.of(args[0]), StandardCharsets.UTF_8)) {
            if (!decomp.openProgram(currentProgram)) throw new RuntimeException("Cannot open program");
            FunctionIterator functions = currentProgram.getFunctionManager().getFunctions(true);
            int n = 0;
            while (functions.hasNext() && n < cap && !monitor.isCancelled()) {
                Function f = functions.next(); n++;
                DecompileResults r = decomp.decompileFunction(f, 15, monitor);
                boolean ok = r.decompileCompleted() && r.getDecompiledFunction() != null;
                String code = ok ? r.getDecompiledFunction().getC() : "";
                boolean truncated = code.length() > 65536;
                if (truncated) code = code.substring(0,65536);
                w.write("{\"name\":"+json(f.getName())+",\"address\":"+json(f.getEntryPoint().toString())+
                    ",\"status\":"+json(ok?"ok":"error")+",\"pseudo_c\":"+json(code)+
                    ",\"truncated\":"+truncated+",\"message\":"+json(r.getErrorMessage())+"}");
                w.newLine();
            }
        } finally { decomp.dispose(); }
    }
}
