import ghidra.program.model.data.*;
import ghidra.program.model.listing.Program;
import java.util.Iterator;
import java.util.List;

/** Invented program with one automatic structure that holds a union through a typedef. */
public class Main {
    static class Named implements DataType {
        final String path; final int size;
        Named(String path, int size) { this.path = path; this.size = size; }
        public String getName() { return path.substring(path.lastIndexOf('/') + 1); }
        public String getPathName() { return path; }
        public String getDisplayName() { return getName(); }
        public int getLength() { return size; }
        public boolean isZeroLength() { return false; }
        public boolean isNotYetDefined() { return false; }
        public SourceArchive getSourceArchive() { return null; }
    }
    static class Record extends Named implements Composite {
        final DataTypeComponent[] fields;
        Record(String path, int size, DataTypeComponent... fields) { super(path, size); this.fields = fields; }
        public int getNumDefinedComponents() { return fields.length; }
        public DataTypeComponent[] getDefinedComponents() { return fields; }
    }
    static class Struct extends Record implements Structure { Struct(String p, int s, DataTypeComponent... f) { super(p, s, f); } }
    static class Choice extends Record implements Union { Choice(String p, int s, DataTypeComponent... f) { super(p, s, f); } }
    static class Alias extends Named implements TypeDef {
        final DataType base;
        Alias(String path, DataType base) { super(path, base.getLength()); this.base = base; }
        public DataType getBaseDataType() { return base; }
    }
    record Field(String name, int offset, DataType type) implements DataTypeComponent {
        public DataType getDataType() { return type; }
        public boolean isBitFieldComponent() { return type instanceof BitFieldDataType; }
        public boolean isZeroBitFieldComponent() { return false; }
        public int getOffset() { return offset; }
        public int getLength() { return type.getLength(); }
        public String getFieldName() { return name; }
        public String getDefaultFieldName() { return "field0_0x" + Integer.toHexString(offset); }
        public boolean isDefaultFieldName(String s) { return getDefaultFieldName().equals(s); }
    }
    public static void main(String[] args) throws Exception {
        DataType number = new Named("/int", 4);
        Record choice = new Choice("/game/Payload", 8, new Field("whole", 0, number), new Field("raw", 0, new Named("/byte[8]", 8)));
        Record item = new Struct("/auto_structs/astruct", 20, new Field(null, 0, number), new Field("payload", 4, new Alias("/PAYLOAD", choice)),
            new Field("bits", 12, new BitFieldDataType(3, 2)), new Field("say \"hi\"\n", 16, number));
        new RFTypes().start(new Program() {
            public int getDefaultPointerSize() { return 8; }
            public Language getLanguage() { return new Language() { public boolean isBigEndian() { return false; } public Object getProcessor() { return "x86"; } }; }
            public Types getDataTypeManager() { return () -> { Iterator<Composite> i = List.<Composite>of(choice, item).iterator(); return i; }; }
        }, args);
    }
}
