// Export bounded decompiler output for authorized binaries only.
// @category ReverseForge
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.util.PseudoDisassembler;
import ghidra.app.util.PseudoInstruction;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.RefType;
import ghidra.program.model.symbol.ReferenceIterator;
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
        if (g != null) { if (code.size() < 256) code.putIfAbsent(at, how); return true; }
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
        while (insns.hasNext() && scanned++ < 65536 && !monitor.isCancelled()) {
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
                    for (int i = 0; i < 256 && bad < 2; i++) {
                        try {
                            Address at = to.add((long)i * step);
                            if (i > 0 && usedElsewhere(at, f)) break;
                            long v = step == 8 ? memory.getLong(at) : form == 0 ? memory.getInt(at) & 0xffffffffL : memory.getInt(at);
                            Address target = form == 1 ? to.add(v) : to.getAddressSpace().getAddress(v);
                            if (v != 0 && memory.contains(target) && note(target, "table", strings, code)) { good++; bad = 0; }
                            else if (form == 0 && v != 0 && isLooseCode(target)) { loose.add(target); bad = 0; }
                            else if (i == 0 && form == 1) break;  // A row of a table can begin with numbers.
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
    // Where the start of a function was learned, when analysis alone did not have it.
    private final Map<Address,String> origin = new LinkedHashMap<>();
    private Address at;  // reading position in the unwind table
    private long unsigned(int size) throws MemoryAccessException {
        Memory m = currentProgram.getMemory(); long v = size == 1 ? m.getByte(at) & 0xffL : size == 2 ? m.getShort(at) & 0xffffL : size == 4 ? m.getInt(at) & 0xffffffffL : m.getLong(at);
        at = at.add(size); return v;
    }
    private long leb(boolean signed) throws MemoryAccessException {
        long v = 0, b; int shift = 0;
        do { b = unsigned(1); v |= (b & 0x7f) << shift; shift += 7; } while ((b & 0x80) != 0 && shift < 63);
        return signed && shift < 64 && (b & 0x40) != 0 ? v | -1L << shift : v;
    }
    // A pointer in one of the forms that DWARF allows, or null when this reader does not know the form.
    private Long pointer(int form) throws MemoryAccessException {
        long here = at.getOffset(), v; int width = currentProgram.getDefaultPointerSize();
        switch (form & 0x0f) {
            case 0: v = unsigned(width); break;
            case 2: v = unsigned(2); break;
            case 3: v = unsigned(4); break;
            case 4: case 12: v = unsigned(8); break;
            case 10: v = (short)unsigned(2); break;
            case 11: v = (int)unsigned(4); break;
            default: return null;
        }
        return (form & 0xf0) == 0 ? Long.valueOf(v) : (form & 0xf0) == 0x10 ? Long.valueOf(width == 4 ? here + v & 0xffffffffL : here + v) : null;
    }
    // True when the first instruction already has a frame: the range is a piece of another function, not a start.
    private boolean insideFrame(Address end) throws MemoryAccessException {
        while (at.compareTo(end) < 0) {
            int op = (int)unsigned(1);
            if (op >= 0x40 && op < 0x80 || op >= 1 && op <= 4) return false;
            if (op >= 0x80 && op < 0xc0 || op == 0x05 || op >= 0x0c && op <= 0x13) return true;
            if (op == 0 || op >= 0xc0 || op == 0x0a || op == 0x0b) continue;
            if (op >= 6 && op <= 8 || op == 0x2e) { leb(false); continue; }
            return false;
        }
        return false;
    }
    // Starts of functions in .eh_frame, which a stripped ELF file keeps because exceptions and backtraces need it.
    private List<Address> unwindStarts(MemoryBlock block) {
        List<Address> out = new ArrayList<>(); Map<Address,Integer> forms = new LinkedHashMap<>(); Map<Address,Boolean> sized = new LinkedHashMap<>();
        Memory memory = currentProgram.getMemory(); Address next = block.getStart();
        try {
            while (next.add(8).compareTo(block.getEnd()) < 0 && out.size() < 100000 && !monitor.isCancelled()) {
                Address record = next; at = record; long length = unsigned(4);
                if (length == 0) { next = at; continue; }
                if (length < 4 || length >= 0xfffffff0L || length > block.getEnd().subtract(at) + 1) break;
                Address field = at; next = at.add(length); long id = unsigned(4);
                if (id == 0) {
                    int version = (int)unsigned(1), form = 0; StringBuilder extra = new StringBuilder();
                    for (long c = unsigned(1); c != 0 && extra.length() < 16; c = unsigned(1)) extra.append((char)c);
                    if (version == 4) unsigned(2);
                    leb(false); leb(true); if (version == 1) unsigned(1); else leb(false);
                    boolean z = extra.length() > 0 && extra.charAt(0) == 'z', known = extra.length() == 0 || z;
                    if (z) leb(false);
                    for (int i = 1; i < extra.length() && known; i++) switch (extra.charAt(i)) {
                        case 'R': form = (int)unsigned(1); break;
                        case 'L': unsigned(1); break;
                        case 'P': known = pointer((int)unsigned(1) & 0x7f & ~0x70) != null; break;
                        case 'S': case 'B': break;
                        default: known = false;
                    }
                    if (known) { forms.put(record, form); sized.put(record, z); }
                    continue;
                }
                Address cie = field.subtract(id); Integer form = forms.get(cie);
                if (form == null) continue;
                Long start = pointer(form), size = pointer(form & 0x0f);
                if (start == null || size == null || size == 0) continue;
                if (sized.get(cie)) { long skip = leb(false); at = at.add(skip); }
                Address a = block.getStart().getNewAddress(start); MemoryBlock code = memory.getBlock(a);
                if (code == null || !code.isInitialized() || !code.isExecute() || code.getName().startsWith(".plt") || insideFrame(next)) continue;
                out.add(a);
            }
        } catch (MemoryAccessException | RuntimeException e) { println("ReverseForge: the unwind table could not be read to the end"); }
        return out;
    }
    // Reached only by jumps of one function, one of them conditional: a piece of that function without a frame.
    private boolean pieceOfAnother(Address a) {
        Function from = null; boolean conditional = false; int n = 0; ReferenceIterator refs = currentProgram.getReferenceManager().getReferencesTo(a);
        while (refs.hasNext()) {
            Reference r = refs.next(); Function g = currentProgram.getFunctionManager().getFunctionContaining(r.getFromAddress());
            if (r.isEntryPointReference()) continue;
            if (!r.getReferenceType().isJump() || g == null || from != null && !from.equals(g)) return false;
            from = g; n++; conditional |= r.getReferenceType().isConditional();
        }
        return n > 0 && conditional;
    }
    private boolean jumpedTo(Address a) {
        for (Reference r : getReferencesTo(a)) if (r.getReferenceType().isJump()) return true;
        return false;
    }
    // A switch whose cases are not known yet. The code after it can be a case and not a function.
    private boolean openSwitch(Function f) {
        InstructionIterator insns = currentProgram.getListing().getInstructions(f.getBody(), true);
        while (insns.hasNext()) {
            Instruction i = insns.next();
            if (!i.getFlowType().isJump() || !i.getFlowType().isComputed()) continue;
            boolean known = false;
            for (Reference r : i.getReferencesFrom()) known |= r.getReferenceType().isJump() || r.getReferenceType().isCall();
            if (!known) return true;
        }
        return false;
    }
    // A program without an unwind table: whole code between known functions, after the padding of the compiler. A guess, and marked as one.
    private int fromGaps() {
        String family = currentProgram.getLanguage().getProcessor().toString(); int made = 0, tried = 0;
        if (!family.equals("x86")) return 0;
        PseudoDisassembler look = new PseudoDisassembler(currentProgram);
        for (MemoryBlock b : currentProgram.getMemory().getBlocks()) {
            if (!b.getName().equals(".text") || !b.isInitialized() || !b.isExecute()) continue;
            Address a = b.getStart(); Function last = null; boolean open = false;
            while (a != null && a.compareTo(b.getEnd()) <= 0 && tried < 200000 && !monitor.isCancelled()) {
                Function f = currentProgram.getFunctionManager().getFunctionContaining(a);
                if (f != null) { if (!f.equals(last)) open = openSwitch(f); last = f; a = f.getBody().getRangeContaining(a).getMaxAddress().next(); continue; }
                Data d = currentProgram.getListing().getDefinedDataContaining(a);
                if (d != null) { a = d.getMaxAddress().next(); continue; }
                tried++;
                PseudoInstruction i = null;
                try { i = look.disassemble(a); } catch (Exception e) { }
                if (i != null && (i.getMnemonicString().startsWith("NOP") || i.getMnemonicString().equals("INT3") || i.toString().equals("XCHG AX,AX"))) { a = a.add(i.getLength()); continue; }
                if (i != null && a.getOffset() % 16 == 0 && (!open || i.getMnemonicString().startsWith("ENDBR")) && !pieceOfAnother(a) && look.checkValidSubroutine(a, true, true, true)) {
                    if (currentProgram.getListing().getInstructionAt(a) == null) disassemble(a);
                    if (createFunction(a, null) != null) { made++; origin.put(a, "gap"); continue; }
                }
                a = a.add(16 - (a.getOffset() & 15));
            }
        }
        return made;
    }
    private boolean unwindTable = false;
    private int fromUnwindTable() {
        List<Address> starts = new ArrayList<>(); int made = 0;
        for (MemoryBlock b : currentProgram.getMemory().getBlocks()) if (b.getName().equals(".eh_frame") && b.isInitialized()) {
            List<Address> all = unwindStarts(b); unwindTable |= all.size() > 8;  // The start files of the compiler bring a few entries of their own.
            for (Address a : all) if (functionAt(a) == null) starts.add(a);
        }
        for (Address a : starts) if (currentProgram.getListing().getInstructionAt(a) == null) disassemble(a);
        // First the starts that no jump reaches. After that every jump to the others belongs to a known function.
        for (int late = 0; late < 2; late++) for (Address a : starts) {
            if (monitor.isCancelled()) return made;
            if (functionAt(a) != null || currentProgram.getListing().getInstructionAt(a) == null || (late == 0 ? jumpedTo(a) : pieceOfAnother(a))) continue;
            if (createFunction(a, null) != null) { made++; origin.put(a, "unwind_table"); }
        }
        return made;
    }
    private String references(Function f) {
        final int instructionCap = 65536, referenceCap = 1024;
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
                // A jump to the start of another function is a call whose return is shared.
                Function other = type.isJump() ? functionAt(ref.getToAddress()) : null;
                boolean tail = other != null && !other.equals(f);
                // Local variables on the stack are no evidence about other code or data.
                if (!type.isCall() && !type.isData() && !tail || ref.getToAddress().isStackAddress() || ref.getToAddress().isRegisterAddress()) continue;
                if (count >= referenceCap) { partial = true; break outer; }
                if (count++ > 0) b.append(",");
                if (type.isCall()) callReference = true;
                String kind = type.isCall() || tail ? (type.isComputed() || insn.getFlowType().isComputed() ? "computed_call" : "call") : "data";
                Function target = tail ? other : type.isCall() ? functionAt(ref.getToAddress()) : null;
                b.append("{\"kind\":").append(json(kind))
                    .append(",\"site\":").append(json(shortText(insn.getAddress().toString(),128)))
                    .append(",\"target\":").append(json(shortText(ref.getToAddress().toString(),128)))
                    .append(",\"target_name\":").append(json(target == null ? "" : shortText(target.getName(),256)))
                    .append(tail ? ",\"tail\":true}" : "}");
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
            int unwound = fromUnwindTable();
            if (unwound > 0) { println("ReverseForge: " + unwound + " functions found through the unwind table"); analyzeChanges(currentProgram); }
            // Two rounds, because a new function can lead to another table.
            for (int round = 0; round < 2 && !monitor.isCancelled(); round++) {
                missing.clear();
                for (Function f : currentProgram.getFunctionManager().getFunctions(true)) constants(f);
                int made = 0;
                for (Address a : new ArrayList<>(missing.keySet())) if (disassemble(a) && createFunction(a, null) != null) { made++; origin.put(a, "data_reference"); }
                if (made == 0) break;
                println("ReverseForge: " + made + " functions found through data references");
                analyzeChanges(currentProgram);
            }
            // Rounds, because analysis then learns the cases of the switches in the new functions.
            for (int round = 0; round < 6 && !unwindTable && currentProgram.getExecutableFormat().contains("ELF") && !monitor.isCancelled(); round++) {
                int guessed = fromGaps();
                if (guessed == 0) break;
                println("ReverseForge: " + guessed + " functions found in gaps of the code"); analyzeChanges(currentProgram);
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
                    ",\"truncated\":"+truncated+",\"message\":"+json(r.getErrorMessage())+",\"xrefs\":"+references(f)+constants(f)+",\"found_by\":"+json(origin.getOrDefault(f.getEntryPoint(), "analysis"))+"}");
                w.newLine();
            }
        } finally { decomp.dispose(); }
    }
}
