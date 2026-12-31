from pathlib import Path
import hashlib
import struct
import zipfile

ELF_MACHINE = {3:"x86", 8:"MIPS", 40:"ARM", 62:"x86_64", 183:"AArch64", 243:"RISC-V"}
PE_MACHINE = {0x14c:"x86", 0x8664:"x86_64", 0x1c4:"ARM", 0xaa64:"AArch64"}

def identify(path: Path) -> dict:
    """Read headers without executing or extracting the target."""
    path = Path(path)
    if not path.is_file():
        raise ValueError("Input must be a regular file")
    h = hashlib.sha256()
    with path.open("rb") as stream:
        head = stream.read(4096)
        h.update(head)
        for chunk in iter(lambda: stream.read(1024*1024), b""):
            h.update(chunk)
    out = {"name":path.name, "size":path.stat().st_size, "sha256":h.hexdigest(),
           "format":"unknown", "architecture":"unknown", "bits":None, "managed":None}
    if head.startswith(b"\x7fELF") and len(head)>=20:
        if head[4] not in (1,2) or head[5] not in (1,2):
            return {**out,"warning":"ELF signature found but the header is not valid"}
        endian = "<" if head[5]==1 else ">"
        machine = struct.unpack_from(endian+"H",head,18)[0]
        out.update(format="ELF", architecture=ELF_MACHINE.get(machine,hex(machine)),
                   bits={1:32,2:64}.get(head[4]), managed=False)
    elif head.startswith(b"MZ") and len(head)>=64:
        off = struct.unpack_from("<I",head,60)[0]
        cut = {**out,"warning":"MZ signature found but no complete PE header"}
        if off > path.stat().st_size - 24:
            return cut
        with path.open("rb") as stream:
            stream.seek(off)
            pe = stream.read(256)
        if pe[:4] != b"PE\0\0" or len(pe)<26:
            return cut
        machine = struct.unpack_from("<H",pe,4)[0]
        magic = struct.unpack_from("<H",pe,24)[0]
        optional_size = struct.unpack_from("<H",pe,20)[0]
        if magic not in (0x10b,0x20b):
            return cut
        bits = 32 if magic==0x10b else 64
        base = 24+(96 if bits==32 else 112)
        clr_offset = base+14*8
        dir_count_offset = base-4
        managed = None
        if optional_size >= clr_offset+8-24 and len(pe)>=clr_offset+8:
            count = struct.unpack_from("<I",pe,dir_count_offset)[0]
            managed = bool(count>14 and struct.unpack_from("<I",pe,clr_offset)[0])
        out.update(format="PE",architecture=PE_MACHINE.get(machine,hex(machine)),bits=bits,managed=managed)
    elif len(head)>=8 and head[:4]==b"dex\n" and head[4:7].isdigit() and head[7]==0:
        out.update(format="DEX",managed=True)
    elif head.startswith(b"\0asm") and len(head)>=8:
        out.update(format="WebAssembly")
    elif head[:4] in (b"\xfe\xed\xfa\xce",b"\xce\xfa\xed\xfe",b"\xfe\xed\xfa\xcf",b"\xcf\xfa\xed\xfe",b"\xca\xfe\xba\xbe"):
        out.update(format="Mach-O-or-Java-class" if head[:4]==b"\xca\xfe\xba\xbe" else "Mach-O")
    elif head.startswith((b"7z\xbc\xaf\x27\x1c",b"Rar!\x1a\x07")):out.update(format="7Z" if head[:1]==b"7" else "RAR")
    elif head.startswith(b"PK\x03\x04"):
        out.update(format="ZIP")
        # Metadata only, never extract.
        try:
            with zipfile.ZipFile(path) as archive:
                entries = archive.namelist()
                if "AndroidManifest.xml" in entries and any(n.startswith("classes") and n.endswith(".dex") for n in entries):
                    out.update(format="APK",managed=True)
                elif any(n.endswith(".class") for n in entries):
                    out.update(format="JAR",managed=True)
        except (OSError,zipfile.BadZipFile):
            out["warning"]="ZIP signature found but central directory could not be read"
    return out
