package ghidra.app.script;
import ghidra.program.model.listing.Program;
import ghidra.util.task.TaskMonitor;
public abstract class GhidraScript {
    protected Program currentProgram; protected TaskMonitor monitor = new TaskMonitor(); private String[] args;
    protected String[] getScriptArgs() { return args; }
    protected abstract void run() throws Exception;
    public void start(Program p, String... a) throws Exception { currentProgram = p; args = a; run(); }
}
