package ghidra.program.model.listing;
import ghidra.program.model.data.Composite;
import java.util.Iterator;
public interface Program {
    interface Types { Iterator<Composite> getAllComposites(); }
    interface Language { boolean isBigEndian(); Object getProcessor(); }
    int getDefaultPointerSize(); Language getLanguage(); Types getDataTypeManager();
}
