package ghidra.program.model.data;
public interface DataType { String getName(); String getPathName(); String getDisplayName(); int getLength(); boolean isZeroLength(); boolean isNotYetDefined(); SourceArchive getSourceArchive(); }
