package ghidra.program.model.data;
public interface Composite extends DataType { int getNumDefinedComponents(); DataTypeComponent[] getDefinedComponents(); }
