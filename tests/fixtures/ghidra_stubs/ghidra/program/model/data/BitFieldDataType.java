package ghidra.program.model.data;
public class BitFieldDataType implements DataType {
    private final int size, offset;
    public BitFieldDataType(int size, int offset) { this.size = size; this.offset = offset; }
    public int getBitSize() { return size; }
    public int getBitOffset() { return offset; }
    public String getName() { return "uint:" + size; }
    public String getPathName() { return "/uint:" + size; }
    public String getDisplayName() { return "uint:" + size; }
    public int getLength() { return 4; }
    public boolean isZeroLength() { return false; }
    public boolean isNotYetDefined() { return false; }
    public SourceArchive getSourceArchive() { return null; }
}
