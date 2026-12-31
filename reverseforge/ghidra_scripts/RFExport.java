// Export bounded decompiler output for authorized binaries only.
// @category ReverseForge
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.decompiler.parallel.DecompilerCallback;
import ghidra.app.decompiler.parallel.ParallelDecompiler;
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
import java.util.Collections;
import java.util.HashMap;
import java.util.IdentityHashMap;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import ghidra.program.model.address.Address;
import ghidra.program.model.block.BasicBlockModel;
import ghidra.program.model.block.CodeBlock;
import ghidra.program.model.block.CodeBlockIterator;
import ghidra.program.model.block.CodeBlockReference;
import ghidra.program.model.block.CodeBlockReferenceIterator;
import ghidra.program.model.pcode.HighFunction;
import ghidra.program.model.pcode.HighGlobal;
import ghidra.program.model.pcode.HighParam;
import ghidra.program.model.pcode.HighVariable;
import ghidra.program.model.pcode.PcodeBlock;
import ghidra.program.model.pcode.PcodeBlockBasic;
import ghidra.program.model.pcode.PcodeOp;
import ghidra.program.model.pcode.Varnode;
import ghidra.program.model.pcode.VarnodeAST;
import ghidra.program.model.symbol.Symbol;
import ghidra.util.task.TaskMonitor;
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
    // A function whose jumps through a table are not solved ends too early. What its table holds behind it are its own places, and no functions.
    private Address asked; private boolean unsolved;
    private boolean labelOf(Address a, Function f) {
        if (a.compareTo(f.getEntryPoint()) <= 0) return false;
        FunctionIterator before = currentProgram.getFunctionManager().getFunctions(a, false);
        if (!before.hasNext() || !before.next().getEntryPoint().equals(f.getEntryPoint())) return false;
        if (!f.getEntryPoint().equals(asked)) {
            asked = f.getEntryPoint(); unsolved = false;
            for (InstructionIterator i = currentProgram.getListing().getInstructions(f.getBody(), true); i.hasNext() && !unsolved;) {
                Instruction x = i.next(); if (!x.getFlowType().isJump() || !x.getFlowType().isComputed()) continue;
                unsolved = true; for (Reference r : x.getReferencesFrom()) if (r.getReferenceType().isJump() && r.getToAddress().isMemoryAddress()) unsolved = false;
            }
        }
        return unsolved;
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
                    if (code.size() > before) for (Address a : loose) if (missing.size() < 256 && !labelOf(a, f)) missing.put(a, true);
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
    // ---- Evidence on request: what the machine code, its blocks and the data flow of one function say. Written once, read in parts.
    private static final int ASM_CAP = 20000, OP_CAP = 40000, BLOCK_CAP = 5000, DATA_CAP = 2000;
    private String place(Address a) { return json(shortText(a.toString(), 128)); }
    private String assembly(Function f) {
        StringBuilder b = new StringBuilder("["); int n = 0; boolean cut = false;
        InstructionIterator insns = currentProgram.getListing().getInstructions(f.getBody(), true);
        while (insns.hasNext()) {
            if (n >= ASM_CAP) { cut = true; break; }
            Instruction i = insns.next();
            b.append(n++ > 0 ? "," : "").append("[").append(place(i.getAddress())).append(",").append(json(shortText(i.toString(), 200))).append("]");
        }
        return b.append("],\"asm_cut\":").append(cut).toString();
    }
    private String blocks(Function f, BasicBlockModel model) throws Exception {
        StringBuilder b = new StringBuilder("["); int n = 0; boolean cut = false;
        CodeBlockIterator all = model.getCodeBlocksContaining(f.getBody(), monitor);
        while (all.hasNext()) {
            if (n >= BLOCK_CAP) { cut = true; break; }
            CodeBlock c = all.next();
            b.append(n++ > 0 ? "," : "").append("[").append(place(c.getFirstStartAddress())).append(",").append(place(c.getMaxAddress())).append(",["); int k = 0;
            CodeBlockReferenceIterator to = c.getDestinations(monitor);
            while (to.hasNext() && k < 1024) {
                CodeBlockReference r = to.next(); if (r.getFlowType().isCall()) continue;
                String how = r.getFlowType().isFallthrough() ? "next" : r.getFlowType().isComputed() ? "switch" : r.getFlowType().isConditional() ? "if" : "jump";
                b.append(k++ > 0 ? "," : "").append("[").append(place(r.getDestinationAddress())).append(",").append(json(how)).append("]");
            }
            b.append("]]");
        }
        return b.append("],\"blocks_cut\":").append(cut).toString();
    }
    // Data that the function reads, writes or passes on: address -> {reads, writes, address taken}.
    private final TreeMap<Address,Boolean> touched = new TreeMap<>();
    private String data(Function f) {
        Map<Address,int[]> seen = new LinkedHashMap<>(); boolean cut = false; Memory memory = currentProgram.getMemory();
        InstructionIterator insns = currentProgram.getListing().getInstructions(f.getBody(), true);
        while (insns.hasNext()) for (Reference r : insns.next().getReferencesFrom()) {
            Address to = r.getToAddress(); RefType t = r.getReferenceType();
            if (!t.isData() || !to.isMemoryAddress() || functionAt(to) != null) continue;
            MemoryBlock block = memory.getBlock(to); if (block == null || block.isExecute() && f.getBody().contains(to)) continue;
            if (seen.size() >= DATA_CAP && !seen.containsKey(to)) { cut = true; continue; }
            int[] c = seen.computeIfAbsent(to, x -> new int[3]);
            if (t.isRead()) c[0]++; if (t.isWrite()) c[1]++; if (!t.isRead() && !t.isWrite()) c[2]++;
        }
        StringBuilder b = new StringBuilder("["); int n = 0;
        for (Map.Entry<Address,int[]> e : seen.entrySet()) {
            touched.put(e.getKey(), true); int[] c = e.getValue();
            b.append(n++ > 0 ? "," : "").append("[").append(place(e.getKey())).append(",").append(c[0]).append(",").append(c[1]).append(",").append(c[2]).append("]");
        }
        return b.append("],\"data_cut\":").append(cut).toString();
    }
    // Data flow after the decompiler cleaned it. Every value is written once, as "number:size", so its uses can be followed.
    private String flow(HighFunction h) {
        StringBuilder b = new StringBuilder("\"flow\":["); int n = 0; boolean cut = false; List<HighVariable> vars = new ArrayList<>(); Map<HighVariable,Integer> number = new IdentityHashMap<>();
        Map<Integer,Integer> owner = new TreeMap<>(); StringBuilder shape = new StringBuilder("["); int m = 0;
        for (PcodeBlockBasic block : h.getBasicBlocks()) {
            shape.append(m++ > 0 ? "," : "").append("[").append(block.getIndex()).append(",").append(place(block.getStart())).append(",[");
            for (int i = 0; i < block.getOutSize(); i++) shape.append(i > 0 ? "," : "").append(block.getOut(i).getIndex());
            shape.append("]]");
            Iterator<PcodeOp> ops = block.getIterator();
            while (ops.hasNext()) {
                PcodeOp op = ops.next();
                if (n >= OP_CAP) { cut = true; break; }
                b.append(n++ > 0 ? "," : "").append("[").append(block.getIndex()).append(",").append(place(op.getSeqnum().getTarget())).append(",").append(json(op.getMnemonic())).append(",").append(value(op.getOutput(), vars, number, owner)).append(",[");
                for (int i = 0; i < op.getNumInputs(); i++) b.append(i > 0 ? "," : "").append(value(op.getInput(i), vars, number, owner));
                b.append("]]");
            }
        }
        b.append("],\"flow_cut\":").append(cut).append(",\"flow_blocks\":").append(shape).append("],\"vars\":["); int k = 0;
        for (HighVariable v : vars) {
            String kind = v instanceof HighParam ? "p" + ((HighParam)v).getSlot() : v instanceof HighGlobal ? "global" : "local"; String name = v.getName();
            if (name == null && v.getSymbol() != null) name = v.getSymbol().getName();
            b.append(k++ > 0 ? "," : "").append("[").append(json(shortText(name, 200))).append(",").append(json(shortText(v.getDataType().getDisplayName(), 200))).append(",").append(json(kind)).append("]");
        }
        b.append("],\"of\":{"); k = 0;
        for (Map.Entry<Integer,Integer> e : owner.entrySet()) b.append(k++ > 0 ? "," : "").append("\"").append(e.getKey()).append("\":").append(e.getValue());
        return b.append("}").toString();
    }
    private String value(Varnode v, List<HighVariable> vars, Map<HighVariable,Integer> number, Map<Integer,Integer> owner) {
        if (v == null) return "null";
        if (v.isConstant()) return "\"#" + Long.toHexString(v.getOffset()) + ":" + v.getSize() + "\"";
        int id = v instanceof VarnodeAST ? ((VarnodeAST)v).getUniqueId() : -1; HighVariable h = v.getHigh();
        if (h != null && !owner.containsKey(id)) { Integer k = number.get(h); if (k == null) { k = vars.size(); vars.add(h); number.put(h, k); } owner.put(id, k); }
        return "\"" + id + ":" + v.getSize() + (v.isAddress() ? "@" + v.getAddress().toString() : v.getAddress().isStackAddress() ? "$" + Long.toHexString(v.getOffset()) : "") + (v.isInput() ? "i" : "") + "\"";
    }
    // Every piece of data that an exported function touches, once.
    private void variables(BufferedWriter w) throws Exception {
        Memory memory = currentProgram.getMemory();
        for (Address a : touched.keySet()) {
            MemoryBlock block = memory.getBlock(a); Data d = currentProgram.getListing().getDefinedDataContaining(a); Symbol s = currentProgram.getSymbolTable().getPrimarySymbol(a); boolean own = d != null && d.getAddress().equals(a); String t = text(a);
            StringBuilder raw = new StringBuilder();
            if (block.isInitialized()) try { for (int i = 0; i < 16 && block.contains(a.add(i)); i++) raw.append(String.format("%02x", memory.getByte(a.add(i)) & 0xff)); } catch (MemoryAccessException | RuntimeException e) { }
            w.write("{\"record\":\"data\",\"address\":" + place(a) + ",\"name\":" + (s == null ? "\"\"" : json(shortText(s.getName(true), 256))) + ",\"given\":" + (s != null && s.getSource() != ghidra.program.model.symbol.SourceType.DEFAULT && s.getSource() != ghidra.program.model.symbol.SourceType.ANALYSIS)
                + ",\"section\":" + json(shortText(block.getName(), 64)) + ",\"writable\":" + block.isWrite() + ",\"size\":" + (own ? d.getLength() : 0) + ",\"type\":" + json(own ? shortText(d.getDataType().getDisplayName(), 200) : "") + ",\"bytes\":\"" + raw + "\",\"text\":" + (t == null ? "null" : json(t)) + (t == null ? rest(memory, block, a) : "") + "}"); w.newLine();
        }
    }
    // Constants that nobody writes: how many bytes stand here up to the next piece of data that is used, and their digest. It tells whether a table changed without keeping it.
    private String rest(Memory memory, MemoryBlock block, Address a) {
        if (block.isWrite() || block.isExecute() || !block.isInitialized()) return "";
        Address next = touched.higherKey(a), end = block.getEnd(); if (next != null && next.compareTo(end) <= 0) end = next.previous();
        try {
            byte[] b = new byte[(int)Math.min(1 << 16, end.subtract(a) + 1)]; int n = memory.getBytes(a, b); byte[] h = java.security.MessageDigest.getInstance("SHA-256").digest(n == b.length ? b : java.util.Arrays.copyOf(b, n));
            StringBuilder out = new StringBuilder(",\"rest\":\"" + n + ":"); for (int i = 0; i < 8; i++) out.append(String.format("%02x", h[i] & 0xff));
            return out.append("\"").toString();
        } catch (MemoryAccessException | java.security.NoSuchAlgorithmException | RuntimeException e) { return ""; }
    }
    // What a compiler leaves about classes for exceptions and dynamic_cast: a name and the base classes. Read from the bytes, not from symbols.
    private long word(Address a, int size) throws MemoryAccessException { Memory m = currentProgram.getMemory(); return size == 8 ? m.getLong(a) : m.getInt(a) & 0xffffffffL; }
    private Address align(Address a, int width) { long skip = a.getOffset() % width; return skip == 0 ? a : a.add(width - skip); }
    private Address spot(long v) {
        try { Address a = currentProgram.getImageBase().getNewAddress(v); MemoryBlock b = currentProgram.getMemory().getBlock(a); return v != 0 && b != null ? a : null; } catch (RuntimeException e) { return null; }
    }
    private String mark(Address a) {  // printable text that ends, also a short one
        StringBuilder b = new StringBuilder();
        try { for (int i = 0; i < 1024; i++) { int c = currentProgram.getMemory().getByte(a.add(i)) & 0xff; if (c == 0) return b.length() == 0 ? null : b.toString(); if (c < 33 || c > 126) return null; b.append((char)c); } } catch (MemoryAccessException | RuntimeException e) { }
        return null;
    }
    private String plain(String mangled) {
        try { ghidra.app.util.demangler.DemangledObject d = ghidra.app.util.demangler.DemanglerUtil.demangle(mangled); if (d != null && d.getNamespace() != null) return d.getNamespace().getNamespaceString(); } catch (RuntimeException e) { }
        return "";
    }
    private final Map<Address,String> classes = new TreeMap<>(); private final Map<Address,Address> classEnd = new HashMap<>();
    private final java.util.regex.Pattern itanium = java.util.regex.Pattern.compile("\\*?(?:N[KVrO]*(?:S[a-z0-9_]*)?(?:\\d+[A-Za-z_$].*)E|S?t?\\d+[A-Za-z_$].*|\\d+[A-Za-z_$].*|Z.+E.*)");
    // A base class of another library, such as std::exception: only the name of the import is here.
    private boolean outsideClass(Address a) {
        if (classes.containsKey(a)) return true;
        for (Symbol s : currentProgram.getSymbolTable().getSymbols(a)) {
            String n = s.getName(true); String text = s.getName().startsWith("_ZTI") ? s.getName().substring(4) : "", name = text.isEmpty() ? n.endsWith("::typeinfo") ? n.substring(0, n.length() - 10) : "" : plain("_ZTI" + text);
            if (name.isEmpty()) continue;
            classes.put(a, "{\"record\":\"class\",\"abi\":\"itanium\",\"address\":" + place(a) + ",\"mangled\":" + json(shortText(text, 1000)) + ",\"name\":" + json(shortText(name, 1000)) + ",\"kind\":\"other library\",\"bases\":[]}"); return true;
        }
        return false;
    }
    // Itanium ABI (GCC, Clang, MinGW): address of the kind, address of the name, then the base classes.
    private boolean itaniumClass(Address a, int depth) {
        if (classes.containsKey(a)) return true;
        int width = currentProgram.getDefaultPointerSize(); MemoryBlock block = currentProgram.getMemory().getBlock(a);
        if (depth > 64 || a.getOffset() % width != 0 || block == null || !block.isInitialized() || block.isExecute()) return false;
        try {
            Address name = spot(word(a.add(width), width)); String text = name == null || currentProgram.getMemory().getBlock(name).isExecute() ? null : mark(name);
            if (text == null || !itanium.matcher(text).matches()) return false;
            String kind = ""; long head = word(a, width); Address from = spot(head - 2L * width);
            if (from != null) for (Symbol s : currentProgram.getSymbolTable().getSymbols(from)) { String n = s.getName(true); for (String k : new String[] {"__vmi_class_type_info", "__si_class_type_info", "__class_type_info"}) if (kind.isEmpty() && n.contains(k)) kind = k; }
            classes.put(a, ""); StringBuilder bases = new StringBuilder(); int n = 0; long third = block.contains(a.add(2L * width + width - 1)) ? word(a.add(2L * width), width) : 0; Address one = spot(third); int size = 2 * width;
            // Without the symbol of the kind, the shape decides: the address of another class, or flags with a small count.
            if (!kind.equals("__class_type_info") && !kind.equals("__vmi_class_type_info") && one != null && (itaniumClass(one, depth + 1) || outsideClass(one))) { if (kind.isEmpty()) kind = "one base, by its shape"; bases.append("[").append(place(one)).append(",0,false,true]"); size = 3 * width; }
            else if (kind.equals("__vmi_class_type_info") || kind.isEmpty() && third != 0) {
                long count = word(a.add(2L * width + 4), 4), flags = word(a.add(2L * width), 4); boolean good = count >= 1 && count <= 256 && flags <= 3; StringBuilder b = new StringBuilder();
                for (int i = 0; i < count && good; i++) {
                    Address at = a.add(2L * width + 8 + (long)i * 2 * width), base = spot(word(at, width)); long f = word(at.add(width), width); if (width == 4) f = (int)f;
                    if (base == null || !itaniumClass(base, depth + 1) && !outsideClass(base)) { good = false; break; }
                    b.append(n++ > 0 ? "," : "").append("[").append(place(base)).append(",").append(f >> 8).append(",").append((f & 1) != 0).append(",").append((f & 2) != 0).append("]");
                }
                if (good) { bases = b; size = 2 * width + 8 + (int)count * 2 * width; if (kind.isEmpty()) kind = "several bases, by its shape"; }
            }
            if (text.startsWith("*")) text = text.substring(1);
            classEnd.put(a, a.add(size - 1));
            classes.put(a, "{\"record\":\"class\",\"abi\":\"itanium\",\"address\":" + place(a) + ",\"mangled\":" + json(shortText(text, 1000)) + ",\"name\":" + json(shortText(plain("_ZTI" + text), 1000)) + ",\"kind\":" + json(kind) + ",\"bases\":[" + bases + "]}");
            return true;
        } catch (MemoryAccessException | RuntimeException e) { classes.remove(a); return false; }
    }
    // Microsoft ABI: the word before a table leads to the name and to the list of all base classes. On x64 the places are distances from the start of the image.
    private String microsoftClass(Address locator) {
        try {
            int width = currentProgram.getDefaultPointerSize(); long base = width == 8 ? currentProgram.getImageBase().getOffset() : 0; if (word(locator, 4) != (width == 8 ? 1 : 0)) return null;
            Address type = spot(base + word(locator.add(12), 4)), tree = spot(base + word(locator.add(16), 4)); if (type == null || tree == null) return null;
            if (!microsoftType(type, tree, base, width, 0)) return null;
            return "{\"class\":" + place(type) + ",\"offset\":" + word(locator.add(4), 4) + "}";
        } catch (MemoryAccessException | RuntimeException e) { return null; }
    }
    private boolean microsoftType(Address type, Address tree, long base, int width, int depth) throws MemoryAccessException {
        if (classes.containsKey(type)) return true;
        String text = mark(type.add(2L * width)); if (depth > 64 || text == null || !text.startsWith(".?A")) return false;
        classes.put(type, ""); StringBuilder b = new StringBuilder(); int n = 0; long count = tree == null ? 0 : word(tree.add(8), 4); Address list = tree == null ? null : spot(base + word(tree.add(12), 4));
        // The list has every base in the order of the tree. After a direct base stand the ones inside it.
        for (long i = 1; list != null && count <= 1024 && i < count; ) {
            Address d = spot(base + word(list.add(4 * i), 4)); if (d == null) break;
            Address t = spot(base + word(d, 4)); long inside = word(d.add(4), 4), shift = (int)word(d.add(8), 4), attributes = word(d.add(20), 4); boolean virtual = (int)word(d.add(12), 4) >= 0;
            if (t == null || inside > 1024 || !microsoftType(t, (attributes & 0x40) != 0 ? spot(base + word(d.add(24), 4)) : null, base, width, depth + 1)) break;
            b.append(n++ > 0 ? "," : "").append("[").append(place(t)).append(",").append(shift).append(",").append(virtual).append(",").append((attributes & 1) == 0).append("]"); i += 1 + inside;
        }
        classes.put(type, "{\"record\":\"class\",\"abi\":\"microsoft\",\"address\":" + place(type) + ",\"mangled\":" + json(shortText(text, 1000)) + ",\"name\":" + json(shortText(microsoftName(text), 1000)) + ",\"kind\":\"\",\"bases\":[" + b + "]}");
        return true;
    }
    private String microsoftName(String text) {
        // .?AVinner@outer@@ is read here. A name with a template goes to the demangler of Ghidra; what it cannot read stays as it is written.
        String t = text.length() > 4 ? text.substring(4) : ""; if (!t.endsWith("@@")) return "";
        if (t.contains("?") || t.contains("$")) {
            try { mdemangler.MDMang m = new mdemangler.MDMang(); m.setMangledSymbol(text.substring(1)); return m.demangleType().toString().replaceAll("(?<![\\w:])(?:class|struct|union|enum) ", "").replace(" >", ">").trim(); }
            catch (mdemangler.MDException | RuntimeException e) { return ""; }
        }
        String[] parts = t.substring(0, t.length() - 2).split("@"); StringBuilder b = new StringBuilder(); for (int i = parts.length - 1; i >= 0; i--) b.append(b.length() > 0 ? "::" : "").append(parts[i]); return b.toString();
    }
    // The class of a table of virtual functions, from the word before it, or null.
    private String classOf(Address first) {
        try {
            int width = currentProgram.getDefaultPointerSize(); Address before = first.subtract(width); if (!currentProgram.getMemory().getBlock(first).contains(before)) return null;
            Address at = spot(word(before, width)); if (at == null) return null;
            String m = microsoftClass(at); if (m != null) return m;
            long top = word(first.subtract(2L * width), width); if (width == 4) top = (int)top;
            return top <= 0 && top > -0x1000000L && itaniumClass(at, 0) ? "{\"class\":" + place(at) + ",\"offset\":" + -top + "}" : null;
        } catch (MemoryAccessException | RuntimeException e) { return null; }
    }
    // Rows of addresses of functions in data: tables of callbacks and virtual functions. The two words before a row tell which.
    private void tables(BufferedWriter w) throws Exception {
        Memory memory = currentProgram.getMemory(); int width = currentProgram.getDefaultPointerSize(), written = 0;
        if (width != 4 && width != 8) return;
        // First every class, then the rows: a table can stand directly before the description of the next class.
        List<MemoryBlock> blocks = new ArrayList<>(); Map<Address,String> virtuals = new HashMap<>();
        for (MemoryBlock block : memory.getBlocks()) {
            if (!block.isInitialized() || block.isExecute() || block.isExternalBlock() || !block.getStart().isMemoryAddress() || block.getName().startsWith(".got") || block.getName().startsWith(".eh") || block.isOverlay()) continue;
            blocks.add(block);
            for (Address a = align(block.getStart(), width); a != null && block.contains(a) && block.getEnd().subtract(a) >= width - 1 && !monitor.isCancelled(); ) {
                try { long v = word(a, width); if (v == 0 || spot(v) != null && functionAt(spot(v)) != null) { String c = classOf(a); if (c != null) virtuals.put(a, c); } a = a.addNoWrap(width); } catch (Exception e) { break; }
            }
        }
        java.util.Set<Address> described = new java.util.HashSet<>();
        for (Map.Entry<Address,Address> k : classEnd.entrySet()) for (Address a = k.getKey(); a.compareTo(k.getValue()) <= 0; a = a.add(width)) described.add(a);
        for (MemoryBlock block : blocks) {
            Address a = align(block.getStart(), width);
            List<Address> row = new ArrayList<>(); Address first = null; boolean virtual = false; String owner = null; int real = 0;
            while (written < 20000 && !monitor.isCancelled()) {
                boolean inside = a != null && block.contains(a) && block.getEnd().subtract(a) >= width - 1; Address g = null; boolean empty = false;
                if (inside && !described.contains(a)) try { long v = word(a, width); empty = v == 0; Address t = v == 0 ? null : spot(v); if (t != null && functionAt(t) != null) g = t; } catch (MemoryAccessException | RuntimeException e) { }
                // A place that code uses by itself begins a new row, and so does a place after the description of a class.
                String here = inside ? virtuals.get(a) : null; boolean own = inside && (here != null || !virtual && getReferencesTo(a).length > 0);
                // In a table of a class, an empty place is a function that this class does not have, such as the destructor of an abstract one.
                boolean goesOn = g != null || virtual && empty && row.size() < 4096;
                if (row.size() > 0 && (!goesOn || own || row.size() >= 4096)) {
                    while (row.size() > 0 && row.get(row.size() - 1) == null) row.remove(row.size() - 1);
                    if (real > 0) {
                        StringBuilder b = new StringBuilder("{\"record\":\"table\",\"address\":" + place(first) + ",\"section\":" + json(shortText(block.getName(), 64)) + ",\"of\":" + (owner == null ? "null" : owner) + ",\"functions\":["); int n = 0;
                        for (Address f : row) b.append(n++ > 0 ? "," : "").append(f == null ? "null" : place(f));
                        w.write(b.append("]}").toString()); w.newLine(); written++;
                    }
                    row.clear(); virtual = false; owner = null; real = 0;
                }
                if (!inside) break;
                if (g != null || row.size() > 0 || here != null) { if (row.isEmpty()) { first = a; owner = here; virtual = here != null; } row.add(g); if (g != null) real++; }
                try { a = a.addNoWrap(width); } catch (Exception e) { a = null; }
            }
        }
        for (String c : classes.values()) if (!c.isEmpty()) { w.write(c); w.newLine(); }
    }
    private static class Row { Address at; boolean ok; String code = "", message, flow = ""; Facts facts; }
    // What the code of one function shows about its own signature, and about those of the functions that it calls.
    private static class Facts { List<String[]> takes = new ArrayList<>(); boolean plain = true, gives; String result = ""; int reads; List<Object[]> calls = new ArrayList<>(); List<Object[]> through = new ArrayList<>(); }
    private Facts facts(HighFunction h) {
        Facts x = new Facts(); ghidra.program.model.pcode.FunctionPrototype p = h.getFunctionPrototype();
        x.gives = !(p.getReturnType() instanceof ghidra.program.model.data.VoidDataType);
        ghidra.program.model.listing.VariableStorage back = x.gives ? p.getReturnStorage() : null; if (back != null && back.isRegisterStorage()) x.result = back.getRegister().getBaseRegister().getName() + ":" + back.size();
        for (int i = 0; i < p.getNumParams(); i++) {
            ghidra.program.model.listing.VariableStorage s = p.getParam(i).getStorage(); ghidra.program.model.lang.Register r = s.isRegisterStorage() ? s.getRegister() : null;
            if (r == null) x.plain = false; else x.takes.add(new String[]{r.getBaseRegister().getName(), "" + s.size()});
        }
        Iterator<? extends PcodeOp> ops = h.getPcodeOps();
        while (ops.hasNext()) {
            PcodeOp o = ops.next();
            for (Varnode v : o.getInputs()) if (v.isInput() && v.isRegister()) {
                ghidra.program.model.lang.Register r = currentProgram.getRegister(v.getAddress(), v.getSize());
                if (r != null) for (int i = 0; i < order.length; i++) if (order[i].equals(r.getBaseRegister().getName())) x.reads = Math.max(x.reads, i + 1);
            }
            if (o.getOpcode() == PcodeOp.CALLIND) { Address slot = slot(o.getInput(0)); if (slot != null) x.through.add(new Object[]{slot, o.getSeqnum().getTarget(), o.getNumInputs() - 1}); }
            if (o.getOpcode() != PcodeOp.CALL) continue;
            Varnode out = o.getOutput(); ghidra.program.model.lang.Register r = out == null ? null : currentProgram.getRegister(out.getAddress(), out.getSize());
            boolean point = false;  // an argument with a point travels in another register, and its place is not known here
            for (int i = 1; i < o.getNumInputs(); i++) if (pointed(o.getInput(i))) point = true;
            x.calls.add(new Object[]{o.getInput(0).getAddress(), o.getNumInputs() - 1, out == null ? 0 : pointed(out) || r != null && r.getBaseRegister().getName().matches("[XYZ]MM.*|ST.*") ? -out.getSize() : out.getSize(), point});
        }
        return x;
    }
    // A table of bytes that starts with zero is shown as ""[i], and one with a zero in it is cut there. The name of the table says where to look.
    private String namedTables(String code, ghidra.app.decompiler.ClangTokenGroup markup) {
        List<ghidra.app.decompiler.ClangNode> nodes = new ArrayList<>(); markup.flatten(nodes); StringBuilder b = new StringBuilder(); int from = 0;
        for (ghidra.app.decompiler.ClangNode n : nodes) {
            String t = n.toString(); if (!(n instanceof ghidra.app.decompiler.ClangToken) || t.length() < 2 || t.charAt(0) != '"') continue;
            int i = code.indexOf(t, from); if (i < 0) break;
            int end = i + t.length(); boolean used = code.startsWith("[", end), odd = used && (t.equals("\"\"") || t.contains("\\x") || t.contains("\\0")) || t.equals("\"\"") && code.startsWith(" + ", end) || t.contains("\\x") && t.matches("\"(?:\\\\x[01][0-9a-f]|\\\\[abtnvfr0])+\""); Address a = odd ? constant((ghidra.app.decompiler.ClangToken)n) : null; Symbol s = a == null ? null : currentProgram.getSymbolTable().getPrimarySymbol(a);
            b.append(code, from, i).append(a == null ? t : s != null && s.getName().matches("[A-Za-z_]\\w*") ? s.getName() : "DAT_" + a); from = end;
            if (a != null) synchronized (touched) { touched.put(a, true); }
        }
        return b.append(code.substring(from)).toString();
    }
    private Address constant(ghidra.app.decompiler.ClangToken t) {
        List<Varnode> seen = new ArrayList<>(); if (t.getVarnode() != null) seen.add(t.getVarnode()); if (t.getPcodeOp() != null) Collections.addAll(seen, t.getPcodeOp().getInputs());
        for (Varnode v : seen) if (v.isConstant() || v.isAddress()) { Address a = v.isAddress() ? v.getAddress() : spot(v.getOffset()); if (a != null && currentProgram.getMemory().contains(a) && functionAt(a) == null) return a; }
        return null;
    }
    // Where in the data the pointer stands that a call goes through, or null.
    private Address slot(Varnode v) {
        for (int i = 0; i < 6 && v != null; i++) {
            if (v.isAddress() && v.getAddress().isLoadedMemoryAddress()) return v.getAddress();
            PcodeOp o = v.getDef(); if (o == null || o.getOpcode() != PcodeOp.COPY && o.getOpcode() != PcodeOp.CAST) return null;
            v = o.getInput(0);
        }
        return null;
    }
    private final Map<Address,Boolean> settledCalls = new HashMap<>();
    // A call through a pointer in the data: the decompiler guesses its arguments, and loses those that the code used before. When the pointer
    // starts with a function whose signature is known, such as free, every call through it has that signature.
    // A signature that was only worked out here is a guess, and one guess does not overrule what the call itself shows.
    private java.util.Set<Address> throughPointers(Map<Address,Row> rows) {
        java.util.Set<Address> callers = new java.util.LinkedHashSet<>(); Memory memory = currentProgram.getMemory(); int size = currentProgram.getDefaultPointerSize();
        for (Row r : rows.values()) if (r.facts != null) for (Object[] c : r.facts.through) try {
            Address place = (Address)c[1]; if (settledCalls.containsKey(place)) continue;
            Address to = spot(word((Address)c[0], size)); Function f = to == null ? null : functionAt(to), caller = functionAt(r.at); if (f != null && f.isThunk()) f = f.getThunkedFunction(true);
            if (f == null || caller == null || f.hasVarArgs() || f.getSignatureSource() == ghidra.program.model.symbol.SourceType.DEFAULT || signed.containsKey(f.getEntryPoint()) || f.getReturnType() == ghidra.program.model.data.DataType.DEFAULT || f.getParameterCount() == (Integer)c[2]) continue;
            settledCalls.put(place, true); ghidra.program.model.pcode.HighFunctionDBUtil.writeOverride(caller, place, f.getSignature()); callers.add(r.at);
        } catch (MemoryAccessException | ghidra.util.exception.InvalidInputException | RuntimeException e) { continue; }
        return callers;
    }
    private boolean pointed(Varnode v) { HighVariable h = v.getHigh(); return h != null && h.getDataType() instanceof ghidra.program.model.data.AbstractFloatDataType; }
    private final String[] order = {"RDI", "RSI", "RDX", "RCX", "R8", "R9"};
    private boolean inOrder(List<String[]> takes) { for (int i = 0; i < takes.size(); i++) if (i >= order.length || !takes.get(i)[0].equals(order[i])) return false; return true; }
    // A function with a variable number of arguments, as compilers for System V on x86-64 write it: all registers for arguments that have
    // no name are saved, and those for numbers with a point only if AL says so. Returns how many have a name, or -1.
    private int namedOfVariadic(Function f) {
        java.util.Set<String> saved = new java.util.HashSet<>(); int n = 0, wide = 0; boolean asked = false;
        for (Instruction i : currentProgram.getListing().getInstructions(f.getBody(), true)) {
            if (++n > 80) break;
            String name = i.getMnemonicString(); Object[] to = i.getNumOperands() == 2 ? i.getOpObjects(0) : new Object[0], from = i.getNumOperands() == 2 ? i.getOpObjects(1) : new Object[0];
            if (name.equals("TEST") && to.length == 1 && from.length == 1 && to[0].toString().equals("AL") && from[0].toString().equals("AL")) { asked = true; continue; }
            if (name.startsWith("MOV") && to.length > 1 && from.length == 1 && i.getDefaultOperandRepresentation(0).contains("[")) { String r = from[0].toString(); if (r.startsWith("XMM") && asked) wide++; else saved.add(r); }
            if (wide >= 8) break;
        }
        if (!asked || wide < 8) return -1;
        int named = 6; while (named > 0 && saved.contains(order[named - 1])) named--;
        return named;
    }
    private String storage(Facts x) {
        if (!x.plain) return "";
        StringBuilder b = new StringBuilder(",\"takes\":[");
        for (int i = 0; i < x.takes.size(); i++) b.append(i > 0 ? "," : "").append(json(x.takes.get(i)[0] + ":" + x.takes.get(i)[1]));
        return b.append("],\"gives\":").append(json(x.result)).toString();
    }
    private final Map<Address,String> signed = new LinkedHashMap<>();
    // Functions whose signature two sides see in a different way. What a function reads by itself counts, and what callers do with its result.
    private List<Function> disagreements(Map<Address,Row> rows) throws Exception {
        Map<Address,int[]> seen = new HashMap<>();  // the size of a result that somebody uses, the same for one with a point, whether an argument has a point, calls by their number of arguments
        for (Row r : rows.values()) if (r.facts != null) for (Object[] c : r.facts.calls) {
            int[] s = seen.computeIfAbsent((Address)c[0], k -> new int[34]); s[3 + Math.min((Integer)c[1], 30)]++; if ((Boolean)c[3]) s[2] = 1;
            int size = (Integer)c[2]; if (size < 0) s[1] = Math.max(s[1], -size); else s[0] = Math.max(s[0], size);
        }
        List<Function> changed = new ArrayList<>(); ghidra.program.model.data.DataType[] sized = {null, ghidra.program.model.data.Undefined1DataType.dataType, ghidra.program.model.data.Undefined2DataType.dataType, null, ghidra.program.model.data.Undefined4DataType.dataType, null, null, null, ghidra.program.model.data.Undefined8DataType.dataType};
        for (Map.Entry<Address,int[]> e : seen.entrySet()) {
            Function f = functionAt(e.getKey()); Row r = rows.get(e.getKey()); int[] s = e.getValue(); String before = signed.getOrDefault(e.getKey(), "");
            if (f == null || f.isThunk() || f.isExternal() || r == null || r.facts == null || !r.facts.plain || r.facts.takes.size() > 14 || before.contains("*")) continue;
            if (before.isEmpty() && f.getSignatureSource() != ghidra.program.model.symbol.SourceType.DEFAULT) continue;
            int own = r.facts.takes.size(); List<String[]> list = r.facts.takes;
            // What a function only hands on, it does not seem to take. Then its callers know better, if most of them say the same.
            int calls = 0, usual = 0, fewest = 31; for (int i = 0; i < 31; i++) if (s[3 + i] > 0) { calls += s[3 + i]; fewest = Math.min(fewest, i); if (s[3 + i] > s[3 + usual]) usual = i; }
            boolean handed = before.isEmpty() && usual > own && s[3 + usual] > 1 && s[3 + usual] * 2 > calls && s[2] == 0 && usual <= order.length && currentProgram.getDefaultPointerSize() == 8 && inOrder(list);
            if (handed) { list = new ArrayList<>(list); for (int i = own; i < usual; i++) list.add(new String[]{order[i], "8"}); }
            // A signature that was settled too early: the code still reads registers for arguments that it leaves out.
            boolean late = before.contains("p") && !before.contains("+") && r.facts.reads > own && inOrder(list) && currentProgram.getDefaultPointerSize() == 8;
            if (late) { list = new ArrayList<>(list); for (int i = own; i < Math.max(r.facts.reads, usual <= order.length && s[2] == 0 ? usual : 0); i++) list.add(new String[]{order[i], "8"}); }
            boolean lost = late || (handed || fewest < own) && !before.contains("p"), result = !r.facts.gives && (s[0] > 0 && s[0] <= 8 && s[1] == 0 || s[0] == 0 && (s[1] == 4 || s[1] == 8)) && !before.contains("r");
            if (!lost && !result) continue;
            List<ghidra.program.model.listing.ParameterImpl> takes = new ArrayList<>(); boolean known = true;
            for (String[] t : list) {
                int size = Integer.parseInt(t[1]); ghidra.program.model.data.DataType d = size > 8 ? null : t[0].startsWith("YMM") || t[0].startsWith("XMM") || t[0].startsWith("ZMM") ? size == 8 ? ghidra.program.model.data.DoubleDataType.dataType : size == 4 ? ghidra.program.model.data.FloatDataType.dataType : null : sized[size];
                if (d == null) known = false; else takes.add(new ghidra.program.model.listing.ParameterImpl(null, d, currentProgram));
            }
            if (!known) continue;
            // The decompiler reads a result only from a signature that is settled as a whole.
            if (result) f.setReturnType(s[1] == 8 ? ghidra.program.model.data.DoubleDataType.dataType : s[1] == 4 ? ghidra.program.model.data.FloatDataType.dataType : sized[s[0] <= 4 ? 4 : 8], ghidra.program.model.symbol.SourceType.ANALYSIS);
            f.replaceParameters(takes, Function.FunctionUpdateType.DYNAMIC_STORAGE_FORMAL_PARAMS, true, ghidra.program.model.symbol.SourceType.ANALYSIS);
            signed.put(e.getKey(), before + "p" + (late ? "+" : "") + (result ? "r" : "")); changed.add(f);
        }
        return changed;
    }
    private boolean judged;
    // The functions that are read now, in address order. An analysis that goes on leaves out what an earlier one has written already.
    private List<Function> chosen(int cap) {
        List<Function> out = new ArrayList<>();
        if (!spots.isEmpty()) { for (Address a : spots) { Function f = functionAt(a); if (f != null && out.size() < cap && !out.contains(f)) out.add(f); } return out; }
        for (Function f : currentProgram.getFunctionManager().getFunctions(true)) { if (out.size() >= cap) break; if (!known.contains(f.getEntryPoint().toString())) out.add(f); }
        return out;
    }
    private final java.util.Set<String> known = new java.util.HashSet<>();
    // Only these functions are read. Their starts, and those of what they call, come from another tool, and the program was not analyzed as a whole.
    private final java.util.Set<Address> spots = new java.util.TreeSet<>();
    private final java.util.Set<Address> beside = new java.util.TreeSet<>();  // what they call: read for its signature, and not written
    private void given(List<String> lines) throws Exception {
        List<Address> all = new ArrayList<>(); int made = 0;
        for (String l : lines) { String[] x = l.split(" "); Address a = toAddr(x[0]); if (a == null || !currentProgram.getMemory().contains(a)) continue; all.add(a); (x[1].equals("1") ? spots : beside).add(a); }
        for (Address a : all) if (currentProgram.getListing().getInstructionAt(a) == null) disassemble(a);
        for (Address a : all) if (functionAt(a) == null && createFunction(a, null) != null) { made++; origin.put(a, "given"); }
        println("ReverseForge: " + made + " functions made from " + all.size() + " given starts");
        if (spots.isEmpty()) throw new IllegalArgumentException("None of the given starts lies in this program");
    }
    // Functions of an earlier analysis that are written again, because the new ones say more about their signature or about one that they call.
    private final java.util.Set<Address> again = new java.util.TreeSet<>();
    private boolean isKnown(Address a) { return known.contains(a.toString()); }
    // How a function was found stays with the program as a tag, for an analysis that goes on later.
    private String foundBy(Function f) {
        String how = origin.get(f.getEntryPoint()); if (how != null) return how;
        for (ghidra.program.model.listing.FunctionTag t : f.getTags()) if (t.getName().startsWith("rf_found_")) return t.getName().substring(9);
        return "analysis";
    }
    private static final int HUGE = 8192;
    // Decompile, compare what callers and callees say, correct the signatures, and decompile again only what that touches.
    private Map<Address,Row> agreed(int cap, DecompilerCallback<Row> decompiler) throws Exception {
        Map<Address,Row> rows = new HashMap<>(); List<Function> todo = new ArrayList<>(); int variadic = 0;
        List<Function> first = chosen(cap); for (Address a : beside) { Function f = functionAt(a); if (f != null && !first.contains(f)) first.add(f); }
        for (Function f : first) {
            todo.add(f); if (f.isThunk() || f.getSignatureSource() != ghidra.program.model.symbol.SourceType.DEFAULT) continue;
            int named = namedOfVariadic(f); if (named < 0) continue;
            List<ghidra.program.model.listing.ParameterImpl> takes = new ArrayList<>();
            for (int i = 0; i < named; i++) takes.add(new ghidra.program.model.listing.ParameterImpl(null, ghidra.program.model.data.Undefined8DataType.dataType, currentProgram));
            f.replaceParameters(takes, Function.FunctionUpdateType.DYNAMIC_STORAGE_FORMAL_PARAMS, true, ghidra.program.model.symbol.SourceType.ANALYSIS);
            f.setVarArgs(true); signed.put(f.getEntryPoint(), "*"); variadic++;
        }
        // A huge function takes seconds each time, and all the others wait for it. It is read again only once, when the signatures are settled.
        long held = 0; java.util.Set<Address> late = new java.util.LinkedHashSet<>();
        for (int round = 0; round < 5 && !todo.isEmpty() && !monitor.isCancelled() && !over("read"); round++) {
            for (int i = 0; i < todo.size() && !monitor.isCancelled() && !over("read"); i += 128) rows.putAll(decompiled(todo.subList(i, Math.min(todo.size(), i + 128)), decompiler));
            if (round == 4 || over("search")) break;
            if (round == 0 && !known.isEmpty()) {
                java.util.Set<Address> called = new java.util.LinkedHashSet<>(); List<Function> old = new ArrayList<>();
                for (Row r : rows.values()) if (r.facts != null) for (Object[] c : r.facts.calls) if (isKnown((Address)c[0])) called.add((Address)c[0]);
                for (Address a : called) { Function f = functionAt(a); if (f != null && !f.isThunk() && !f.isExternal() && f.getSignatureSource() == ghidra.program.model.symbol.SourceType.DEFAULT) old.add(f); }
                for (int i = 0; i < old.size() && !monitor.isCancelled(); i += 128) rows.putAll(decompiled(old.subList(i, Math.min(old.size(), i + 128)), decompiler));
            }
            List<Function> changed = disagreements(rows); java.util.Set<Address> touched = new java.util.LinkedHashSet<>();
            for (Function f : changed) touched.add(f.getEntryPoint());
            for (Row r : rows.values()) if (r.facts != null) for (Object[] c : r.facts.calls) { Function f = functionAt((Address)c[0]); if (f != null && changed.contains(f)) touched.add(r.at); }
            java.util.Set<Address> callers = throughPointers(rows); if (!callers.isEmpty()) println("ReverseForge: " + callers.size() + " functions call through a pointer to a known function"); touched.addAll(callers);
            if (!known.isEmpty()) {
                for (Function f : changed) for (Reference x : getReferencesTo(f.getEntryPoint())) { Function by = x.getReferenceType().isCall() ? currentProgram.getFunctionManager().getFunctionContaining(x.getFromAddress()) : null; if (by != null && isKnown(by.getEntryPoint())) touched.add(by.getEntryPoint()); }
                for (Address a : touched) if (isKnown(a)) again.add(a);
            }
            println("ReverseForge: " + changed.size() + " signatures corrected, " + touched.size() + " functions to read again"); todo = new ArrayList<>(); for (Address a : touched) { Function f = functionAt(a); if (f != null) if (f.getBody().getNumAddresses() > HUGE) late.add(a); else todo.add(f); }
            if (todo.isEmpty() || round == 3) { for (Address a : late) todo.add(functionAt(a)); late.clear(); round = 3; }
        }
        println("ReverseForge: " + variadic + " functions with a variable number of arguments");
        // The text waits in memory until it is written. In a big program only part of it does, and the rest is made again.
        for (Iterator<Row> i = rows.values().iterator(); i.hasNext();) { Row r = i.next(); held += r.code.length() + r.flow.length(); if (held > 60000000L) i.remove(); }
        return rows;
    }
    // Whether the time for this part is over, as RFOptions.java set it.
    private static boolean over(String part) { return System.currentTimeMillis() > Long.getLong("reverseforge." + part, Long.MAX_VALUE); }
    // Fifteen seconds are enough for nearly every function, but a clock also runs on a busy computer, and the hardest functions of a program are often its
    // most important ones. Only those that ran out of time get one more try, with a minute.
    private static final int EACH = 15, PATIENT = 60;
    private int saved, tried;
    private void patient(List<Function> some, Map<Address,Row> done, DecompilerCallback<Row> decompiler) throws Exception {
        List<Function> slow = new ArrayList<>();
        for (Function f : some) { Row r = done.get(f.getEntryPoint()); if (r != null && !r.ok && r.message != null && r.message.contains("timeout")) slow.add(f); }
        if (slow.isEmpty() || over("read")) return;
        decompiler.setTimeout(PATIENT); tried += slow.size();
        try { for (Map.Entry<Address,Row> e : decompiled(slow, decompiler).entrySet()) if (e.getValue().ok) { done.put(e.getKey(), e.getValue()); saved++; } } finally { decompiler.setTimeout(EACH); }
    }
    // The decompiler runs as separate programs, one for each function that is read at the same time.
    private Map<Address,Row> decompiled(List<Function> some, DecompilerCallback<Row> decompiler) throws Exception {
        Map<Address,Row> out = new HashMap<>();
        for (Row r : ParallelDecompiler.decompileFunctions(decompiler, some, monitor)) if (r != null) out.put(r.at, r);
        return out;
    }
    @Override protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 2 || args.length > 5) throw new IllegalArgumentException("output JSONL, max functions, an optional detail file (- for none) an optional list of addresses to leave out (- for none) and an optional list of the only ones to read required");
        int cap = Integer.parseInt(args[1]); boolean detailed = args.length > 2 && !args[2].equals("-"); if (args.length >= 4 && !args[3].equals("-")) known.addAll(Files.readAllLines(Path.of(args[3]), StandardCharsets.UTF_8)); judged = System.getenv("RF_PLAIN") == null;
        DecompilerCallback<Row> decompiler = new DecompilerCallback<Row>(currentProgram, d -> d.toggleSyntaxTree(detailed)) {
            @Override public Row process(DecompileResults r, TaskMonitor m) {
                Row x = new Row(); x.at = r.getFunction().getEntryPoint(); x.ok = r.decompileCompleted() && r.getDecompiledFunction() != null; x.message = r.getErrorMessage();
                if (x.ok) x.code = r.getDecompiledFunction().getC();
                if (x.ok && (x.code.contains("\"[") || x.code.contains("\"\" + ") || x.code.contains("\\x"))) try { x.code = namedTables(x.code, r.getCCodeMarkup()); } catch (RuntimeException e) { }
                if (x.ok && detailed && judged && r.getHighFunction() != null) try { x.facts = facts(r.getHighFunction()); } catch (RuntimeException e) { x.facts = null; }
                if (x.ok && detailed && r.getHighFunction() != null) try { x.flow = flow(r.getHighFunction()); } catch (RuntimeException e) { x.flow = ""; }
                return x;
            }
        };
        decompiler.setTimeout(EACH);
        try (BufferedWriter w = Files.newBufferedWriter(Path.of(args[0]), StandardCharsets.UTF_8); BufferedWriter more = detailed ? Files.newBufferedWriter(Path.of(args[2]), StandardCharsets.UTF_8) : null) {
            boolean few = args.length == 5; if (few) given(Files.readAllLines(Path.of(args[4]), StandardCharsets.UTF_8));
            // Ghidra's own analysis then runs from these functions: what the system functions take, which calls do not return, the cases of a switch.
            if (few) analyzeChanges(currentProgram);
            int unwound = few ? 0 : fromUnwindTable();  // the starts themselves cost seconds; only the analysis of what they show costs more
            if (unwound > 0) { println("ReverseForge: " + unwound + " functions found through the unwind table"); analyzeChanges(currentProgram); }
            // Two rounds, because a new function can lead to another table.
            for (int round = 0; round < 2 && !few && !over("search") && !monitor.isCancelled(); round++) {
                missing.clear();
                for (Function f : currentProgram.getFunctionManager().getFunctions(true)) constants(f);
                int made = 0;
                for (Address a : new ArrayList<>(missing.keySet())) if (disassemble(a) && createFunction(a, null) != null) { made++; origin.put(a, "data_reference"); }
                if (made == 0) break;
                println("ReverseForge: " + made + " functions found through data references");
                analyzeChanges(currentProgram);
            }
            // Rounds, because analysis then learns the cases of the switches in the new functions.
            for (int round = 0; round < 6 && !few && !unwindTable && currentProgram.getExecutableFormat().contains("ELF") && !over("search") && !monitor.isCancelled(); round++) {
                int guessed = fromGaps();
                if (guessed == 0) break;
                println("ReverseForge: " + guessed + " functions found in gaps of the code"); analyzeChanges(currentProgram);
            }
            // Before this point nothing is written, so every function appears once and in address order.
            for (Map.Entry<Address,String> e : origin.entrySet()) { Function f = functionAt(e.getKey()); if (f != null) f.addTag("rf_found_" + e.getValue()); }
            BasicBlockModel model = new BasicBlockModel(currentProgram);
            if (detailed) { more.write("{\"record\":\"program\",\"pointer_size\":" + currentProgram.getDefaultPointerSize() + ",\"big_endian\":" + currentProgram.getLanguage().isBigEndian() + ",\"processor\":" + json(currentProgram.getLanguage().getProcessor().toString()) + ",\"image_base\":" + place(currentProgram.getImageBase()) + "}"); more.newLine(); }
            Map<Address,Row> ready = judged && detailed ? agreed(cap, decompiler) : new HashMap<>();
            List<Function> functions = chosen(cap); for (Address a : again) { Function f = functionAt(a); if (f != null) functions.add(f); }
            for (int n = 0; n < functions.size() && !monitor.isCancelled(); n += 128) {
                if (over("read") && n > 0) { println("ReverseForge: the time ended after " + n + " of " + functions.size() + " functions"); break; }
                List<Function> some = functions.subList(n, Math.min(functions.size(), n + 128));
                List<Function> open = new ArrayList<>(); for (Function f : some) if (!ready.containsKey(f.getEntryPoint())) open.add(f);
                Map<Address,Row> done = open.isEmpty() ? new HashMap<>() : decompiled(open, decompiler);
                for (Function f : some) { Row r = ready.remove(f.getEntryPoint()); if (r != null) done.put(f.getEntryPoint(), r); }
                patient(some, done, decompiler);
                for (Function f : some) {
                    Row r = done.get(f.getEntryPoint());
                    if (r == null) { r = new Row(); r.message = "The decompiler gave no answer"; }
                    boolean truncated = r.code.length() > 65536;
                    w.write("{\"name\":"+json(f.getName())+",\"address\":"+json(f.getEntryPoint().toString())+
                        ",\"status\":"+json(r.ok?"ok":"error")+",\"pseudo_c\":"+json(truncated ? r.code.substring(0,65536) : r.code)+
                        ",\"truncated\":"+truncated+",\"message\":"+json(r.message)+",\"xrefs\":"+references(f)+constants(f)+",\"found_by\":"+json(foundBy(f))+"}");
                    w.newLine();
                    if (!detailed || !f.getEntryPoint().isMemoryAddress() || f.isExternal()) continue;
                    more.write("{\"record\":\"function\",\"address\":" + place(f.getEntryPoint()) + ",\"asm\":" + assembly(f) + ",\"blocks\":" + blocks(f, model) + ",\"data\":" + data(f) + (r.facts == null ? "" : storage(r.facts)) + (r.flow.isEmpty() ? "" : "," + r.flow) + "}"); more.newLine();
                }
            }
            if (tried > 0) println("ReverseForge: " + saved + " of " + tried + " functions that ran out of time were read in a second try");
            if (detailed) { variables(more); tables(more); more.write("{\"record\":\"end\"}"); more.newLine(); }
        } finally { decompiler.dispose(); }
    }
}
