// Export the BSim signature of every function: hashes of its data flow, without names or addresses.
// BSim is a part of Ghidra. No database is made or asked.
// @category ReverseForge
import ghidra.app.script.GhidraScript;
import ghidra.features.bsim.query.FunctionDatabase;
import ghidra.features.bsim.query.GenSignatures;
import ghidra.features.bsim.query.client.Configuration;
import ghidra.features.bsim.query.description.FunctionDescription;
import ghidra.program.model.listing.FunctionManager;
import generic.lsh.vector.HashEntry;
import generic.lsh.vector.LSHVectorFactory;
import java.io.BufferedWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Iterator;
import java.util.Locale;

public class RFSign extends GhidraScript {
    @Override protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length != 2 && args.length != 3) throw new IllegalArgumentException("output JSONL, max functions and an optional list of addresses to leave out required");
        java.util.Set<String> known = args.length == 3 ? new java.util.HashSet<>(Files.readAllLines(Path.of(args[2]), StandardCharsets.UTF_8)) : java.util.Set.of();
        int cap = Integer.parseInt(args[1]), n = 0;
        LSHVectorFactory vectors = FunctionDatabase.generateLSHVectorFactory();
        Configuration c = FunctionDatabase.loadConfigurationTemplate("medium_nosize");
        vectors.set(c.weightfactory, c.idflookup, c.info.settings);
        GenSignatures g = new GenSignatures(false);
        try (BufferedWriter w = Files.newBufferedWriter(Path.of(args[0]), StandardCharsets.UTF_8)) {
            g.setVectorFactory(vectors);
            // The place is only a label that BSim asks for. It is not opened and not exported.
            g.openProgram(currentProgram, null, null, null, "ghidra://localhost/reverseforge", "/reverseforge");
            FunctionManager all = currentProgram.getFunctionManager();
            // Only the functions that RFExport writes: in a big program the rest would cost more than all of them.
            java.util.List<ghidra.program.model.listing.Function> some = new java.util.ArrayList<>();
            for (ghidra.program.model.listing.Function f : all.getFunctions(true)) { if (some.size() >= cap) break; if (!known.contains(f.getEntryPoint().toString())) some.add(f); }
            Iterator<ghidra.program.model.listing.Function> chosen = some.iterator();
            g.scanFunctions(new ghidra.program.model.listing.FunctionIterator() {
                @Override public boolean hasNext() { return chosen.hasNext(); }
                @Override public ghidra.program.model.listing.Function next() { return chosen.next(); }
                @Override public Iterator<ghidra.program.model.listing.Function> iterator() { return chosen; }
            }, some.size(), monitor);
            w.write("{\"format\":\"bsim\",\"template\":\"medium_nosize\",\"settings\":" + c.info.settings + "}"); w.newLine();
            Iterator<FunctionDescription> it = g.getDescriptionManager().listAllFunctions();
            while (it.hasNext() && n < cap && !monitor.isCancelled()) {
                FunctionDescription d = it.next();
                if (d.getSignatureRecord() == null) continue;
                StringBuilder b = new StringBuilder("{\"offset\":\"" + Long.toHexString(d.getAddress()) + "\",\"v\":["); int k = 0;
                for (HashEntry h : d.getSignatureRecord().getLSHVector().getEntries()) {
                    if (k++ > 0) b.append(",");
                    b.append("[").append(h.getHash() & 0xffffffffL).append(",").append(h.getTF()).append(",").append(String.format(Locale.ROOT, "%.4f", h.getCoeff())).append("]");
                }
                w.write(b.append("]}").toString()); w.newLine(); n++;
            }
        } finally { g.dispose(); }
    }
}
