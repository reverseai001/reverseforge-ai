package ghidra.program.model.data;
public interface DataTypeComponent { DataType getDataType(); boolean isBitFieldComponent(); boolean isZeroBitFieldComponent(); int getOffset(); int getLength(); String getFieldName(); String getDefaultFieldName(); boolean isDefaultFieldName(String s); }
