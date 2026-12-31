// Runs before the analysis: limits for the analyzers that use the decompiler, the time at which the export has to end, and what the quick map knows already.
// @category ReverseForge
import ghidra.app.plugin.core.analysis.AutoAnalysisManager;
import ghidra.app.script.GhidraScript;
import ghidra.app.services.Analyzer;
import ghidra.app.util.importer.MessageLog;
import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressSet;
import ghidra.program.model.data.ArrayDataType;
import ghidra.program.model.data.Undefined;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.symbol.RefType;
import ghidra.program.model.symbol.SourceType;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

public class RFOptions extends GhidraScript {
    // No analyzer is turned off here. Each one keeps its work, but one function cannot hold up the whole program.
    static final String[] USE_DECOMPILER = {"Decompiler Switch Analysis", "Decompiler Parameter ID", "Call Convention ID"};
    @Override protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length != 2 && args.length != 3) throw new IllegalArgumentException("seconds for one function and seconds for everything required, and a file with known starts and jumps");
        // What is written in time is a result, also when it is not everything: the search for functions ends first, then the reading, and the rest is for the files.
        long now = System.currentTimeMillis(), all = 10L * Integer.parseInt(args[1]);
        System.setProperty("reverseforge.search", Long.toString(now + 65 * all)); System.setProperty("reverseforge.read", Long.toString(now + 85 * all));
        if (args[0].equals("-")) return;
        Map<String,String> options = new TreeMap<>(getCurrentAnalysisOptionsAndValues(currentProgram));
        for (String name : USE_DECOMPILER) { String key = name + ".Analysis Decompiler Timeout (sec)"; if (options.containsKey(key)) setAnalysisOption(currentProgram, key, args[0]); }
        println("ReverseForge: " + args[0] + " seconds for one function during the analysis");
        if (args.length == 3) known(Files.readAllLines(Path.of(args[2]), StandardCharsets.US_ASCII));
    }
    // F start: a function. S start: a stub that only leads to a function of another file. J place targets: a jump through a table, and every place that it leads to. The tables of the program itself say both.
    // T start bytes width: a table inside the code, as the compiler of Microsoft writes it. The analyzer that would mark it has no work left, and a table that nothing marks is read as a function.
    // Ghidra would find them one by one and read whole functions again after each; what has references already is not searched for again.
    private void known(List<String> lines) throws Exception {
        long began = System.currentTimeMillis(); AddressSet starts = new AddressSet(), stubs = new AddressSet(); List<Address[]> jumps = new ArrayList<>();
        for (String line : lines) {
            String[] part = line.split(" "); Address at = toAddr(part[1]);
            if (at == null || !currentProgram.getMemory().contains(at)) continue;
            if (part[0].equals("F")) { starts.add(at); continue; }
            if (part[0].equals("S")) { stubs.add(at); continue; }
            if (part[0].equals("T")) { table(at, Integer.parseInt(part[2]), Integer.parseInt(part[3])); continue; }
            Address[] row = new Address[part.length - 1]; for (int i = 0; i < row.length; i++) row[i] = toAddr(part[i + 1]);
            jumps.add(row);
        }
        endless(); read(stubs); int through = make(stubs);
        read(starts);
        // The way behind one jump can hold the next one.
        int ways = 0;
        for (boolean more = true; more && !monitor.isCancelled();) {
            more = false; AddressSet next = new AddressSet(); List<Address[]> left = new ArrayList<>();
            for (Address[] row : jumps) {
                Instruction i = getInstructionAt(row[0]);
                if (i == null) { left.add(row); continue; }
                if (!i.getFlowType().isJump() || !i.getFlowType().isComputed()) continue;
                for (int n = 1; n < row.length; n++) { i.addMnemonicReference(row[n], RefType.COMPUTED_JUMP, SourceType.ANALYSIS); next.add(row[n]); }
                ways++; more = true;
            }
            read(next); jumps = left;
        }
        int made = make(starts);
        println("ReverseForge: " + made + " functions, " + through + " stubs and " + ways + " jumps through tables known before the analysis, " + (System.currentTimeMillis() - began) / 1000 + " s");
    }
    private int made(Address at) { return getInstructionAt(at) != null && getFunctionAt(at) == null && createFunction(at, null) != null ? 1 : 0; }
    private int make(AddressSet at) { int n = 0; for (Address a : at.getAddresses(true)) n += made(a); return n; }
    // Ghidra has to know which functions never return, such as exit and __stack_chk_fail, before the first instruction is read. Told later, it repairs the code
    // behind each call one by one: in SQLite that took 263 seconds instead of 59 (docs/BENCHMARK.md 16). This is its own analyzer with its own names, only earlier. A stub takes the mark from the function that it leads to.
    private void endless() {
        Analyzer names = AutoAnalysisManager.getAnalysisManager(currentProgram).getAnalyzer("Non-Returning Functions - Known");
        try { if (names != null && names.canAnalyze(currentProgram)) names.added(currentProgram, currentProgram.getMemory(), monitor, new MessageLog()); }
        catch (Exception e) { println("ReverseForge: functions that never return are only known later: " + e.getClass().getSimpleName()); }
    }
    private void table(Address at, int bytes, int width) {
        try { createData(at, new ArrayDataType(Undefined.getUndefinedDataType(width), bytes / width, width)); }
        catch (Exception e) { println("ReverseForge: the table at " + at + " stays without a mark: " + e.getClass().getSimpleName()); }
    }
    private void read(AddressSet at) {
        AddressSet open = new AddressSet(); for (Address a : at.getAddresses(true)) if (getInstructionAt(a) == null) open.add(a);
        if (!open.isEmpty()) new DisassembleCommand(open, null, true).applyTo(currentProgram, monitor);
    }
}
