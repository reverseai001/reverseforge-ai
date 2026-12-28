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
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Data;
import ghidra.program.model.mem.Memory;
import ghidra.program.model.mem.MemoryAccessException;
import ghidra.program.model.mem.MemoryBlock;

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
    // Text at an address: a string that Ghidra defined, or printable bytes with an end mark. The second is a guess.
    private String text(Address at) {
        Data d = currentProgram.getListing().getDefinedDataAt(at);
        if (d != null && d.hasStringValue() && d.getValue() != null) return shortText(d.getValue().toString(), 200);
        MemoryBlock block = currentProgram.getMemory().getBlock(at);
        if (block == null || !block.isInitialized() || block.isExecute()) return null;
        StringBuilder b = new StringBuilder();
        try {
            for (int i = 0; i <= 200; i++) {
                int c = currentProgram.getMemory().getByte(at.add(i)) & 0xff;
                if (c == 0) return b.length() >= 3 ? b.toString() : null;
                if ((c < 32 || c > 126) && c != 9 && c != 10 && c != 13) return null;
                b.append((char)c);
            }
        } catch (MemoryAccessException | RuntimeException e) { return null; }
        return b.substring(0, 200);
    }
    // Code addresses used as data, directly or in a table next to known functions, that analysis did not turn into functions.
    private final Map<Address,Boolean> missing = new LinkedHashMap<>();
    private Function functionAt(Address at) { return currentProgram.getFunctionManager().getFunctionAt(at); }
    private boolean isLooseCode(Address at) {
        MemoryBlock block = currentProgram.getMemory().getBlock(at);
        return block != null && block.isInitialized() && block.isExecute() && currentProgram.getFunctionManager().getFunctionContaining(at) == null;
    }
    private boolean usedElsewhere(Address at, Function f) {
        int n = 0;
        for (Reference r : getReferencesTo(at)) {
            if (n++ > 50) return true;
            if (r.getReferenceType().isRead() || r.getReferenceType().isData()) {
                Function g = currentProgram.getFunctionManager().getFunctionContaining(r.getFromAddress());
                if (g != null && !g.equals(f)) return true;
            }
        }
        return false;
    }
    private boolean note(Address at, String how, Map<String,String> strings, Map<Address,String> code) {
        Function g = functionAt(at);
        if (g != null) { if (code.size() < 32) code.putIfAbsent(at, how); return true; }
        String s = text(at);
        if (s == null || s.isEmpty()) return false;
        if (strings.size() < 32) strings.putIfAbsent(s, how);
        return true;
    }
    // Strings and functions that a function reaches through data: directly, or through a small table of pointers or offsets.
    private String constants(Function f) {
        Memory memory = currentProgram.getMemory();
        Map<String,String> strings = new LinkedHashMap<>(); Map<Address,String> code = new LinkedHashMap<>();
        int scanned = 0, width = currentProgram.getDefaultPointerSize();
        InstructionIterator insns = currentProgram.getListing().getInstructions(f.getBody(), true);
        while (insns.hasNext() && scanned++ < 4096 && !monitor.isCancelled()) {
            for (Reference ref : insns.next().getReferencesFrom()) {
                Address to = ref.getToAddress();
                if (!ref.getReferenceType().isData() || !to.isMemoryAddress() || memory.getBlock(to) == null) continue;
                if (note(to, "direct", strings, code)) continue;
                // An address of code that is passed on, such as main in a program without symbols.
                if (isLooseCode(to) && currentProgram.getListing().getInstructionAt(to) != null && missing.size() < 256) { missing.put(to, true); continue; }
                MemoryBlock block = memory.getBlock(to);
                if (!block.isInitialized() || block.isExecute() || width != 4 && width != 8) continue;
                for (int form = 0; form < 2; form++) {
                    int step = form == 0 ? width : 4, bad = 0, good = 0, before = code.size();
                    List<Address> loose = new ArrayList<>();
                    for (int i = 0; i < 24 && bad < 2; i++) {
                        try {
                            Address at = to.add((long)i * step);
                            if (i > 0 && usedElsewhere(at, f)) break;
                            long v = step == 8 ? memory.getLong(at) : form == 0 ? memory.getInt(at) & 0xffffffffL : memory.getInt(at);
                            Address target = form == 1 ? to.add(v) : to.getAddressSpace().getAddress(v);
                            if (v != 0 && memory.contains(target) && note(target, "table", strings, code)) { good++; bad = 0; }
                            else if (form == 0 && v != 0 && isLooseCode(target)) { loose.add(target); bad = 0; }
                            else if (i == 0) break;
                            else bad++;
                        } catch (MemoryAccessException | RuntimeException e) { break; }
                    }
                    if (code.size() > before) for (Address a : loose) if (missing.size() < 256) missing.put(a, true);
                    if (good > 0) break;
                }
            }
        }
        StringBuilder b = new StringBuilder(",\"strings\":["); int n = 0;
        for (Map.Entry<String,String> e : strings.entrySet()) b.append(n++ > 0 ? "," : "").append("{\"text\":").append(json(e.getKey())).append(",\"how\":").append(json(e.getValue())).append("}");
        b.append("],\"code_refs\":["); n = 0;
        for (Map.Entry<Address,String> e : code.entrySet()) b.append(n++ > 0 ? "," : "").append("{\"target\":").append(json(shortText(e.getKey().toString(),128)))
            .append(",\"target_name\":").append(json(shortText(functionAt(e.getKey()).getName(),256))).append(",\"how\":").append(json(e.getValue())).append("}");
        return b.append("]").toString();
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
            // Two rounds, because a new function can lead to another table.
            for (int round = 0; round < 2 && !monitor.isCancelled(); round++) {
                missing.clear();
                for (Function f : currentProgram.getFunctionManager().getFunctions(true)) constants(f);
                int made = 0;
                for (Address a : new ArrayList<>(missing.keySet())) if (disassemble(a) && createFunction(a, null) != null) made++;
                if (made == 0) break;
                println("ReverseForge: " + made + " functions found through data references");
                analyzeChanges(currentProgram);
            }
            // Before this point nothing is written, so every function appears once and in address order.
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
                    ",\"truncated\":"+truncated+",\"message\":"+json(r.getErrorMessage())+",\"xrefs\":"+references(f)+constants(f)+"}");
                w.newLine();
            }
        } finally { decomp.dispose(); }
    }
}
