// Export bounded decompiler output for authorized binaries only.
// @category ReverseForge
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.RefType;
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
    private String shortText(String s, int cap) {
        return s == null ? "" : s.substring(0, Math.min(s.length(), cap));
    }
    private String references(Function f) {
        final int instructionCap = 4096, referenceCap = 64;
        int scanned = 0, count = 0;
        boolean partial = false;
        StringBuilder b = new StringBuilder("[");
        InstructionIterator insns = currentProgram.getListing().getInstructions(f.getBody(), true);
        outer: while (insns.hasNext()) {
            if (monitor.isCancelled() || scanned >= instructionCap || count >= referenceCap) {
                partial = true; break;
            }
            Instruction insn = insns.next(); scanned++;
            boolean callReference = false;
            for (Reference ref : insn.getReferencesFrom()) {
                RefType type = ref.getReferenceType();
                if (!type.isCall() && !type.isData()) continue;
                if (count >= referenceCap) { partial = true; break outer; }
                if (count++ > 0) b.append(",");
                if (type.isCall()) callReference = true;
                String kind = type.isCall() ? (type.isComputed() || insn.getFlowType().isComputed() ? "computed_call" : "call") : "data";
                Function target = type.isCall() ? currentProgram.getFunctionManager().getFunctionAt(ref.getToAddress()) : null;
                b.append("{\"kind\":").append(json(kind))
                    .append(",\"site\":").append(json(shortText(insn.getAddress().toString(),128)))
                    .append(",\"target\":").append(json(shortText(ref.getToAddress().toString(),128)))
                    .append(",\"target_name\":").append(json(target == null ? "" : shortText(target.getName(),256)))
                    .append("}");
            }
            if (insn.getFlowType().isCall() && !callReference) {
                if (count >= referenceCap) { partial = true; break; }
                if (count++ > 0) b.append(",");
                b.append("{\"kind\":\"unresolved_call\",\"site\":")
                    .append(json(shortText(insn.getAddress().toString(),128)))
                    .append(",\"target\":null,\"target_name\":\"\"}");
            }
        }
        return b.append("],\"xref_partial\":").append(partial).append(",\"instructions_scanned\":").append(scanned).toString();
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
                    ",\"truncated\":"+truncated+",\"message\":"+json(r.getErrorMessage())+",\"xrefs\":"+references(f)+"}");
                w.newLine();
            }
        } finally { decomp.dispose(); }
    }
}
