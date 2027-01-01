// A small program around smbedit-core (https://github.com/AxBolduc/smbedit, MIT), which reads the files of PhyreEngine of a sold game without any part of ReverseForge.
// The pilot (scripts/pilot-phyre.py) puts it into the examples of that project on a machine of GitHub. FOLDER holds small.phyre files with a big.phyre beside each.
use smbedit_core::assets::texture::Texture;
use smbedit_core::phyre::{cluster::Cluster, fixups::Fixups};
fn main() {
    let folder = std::path::PathBuf::from(std::env::args().nth(1).expect("FOLDER"));
    let mut names: Vec<_> = std::fs::read_dir(&folder).unwrap().map(|e| e.unwrap().path()).filter(|p| p.to_string_lossy().ends_with(".phyre")).collect();
    names.sort();
    for p in names {
        let name = p.file_name().unwrap().to_string_lossy().to_string();
        let said = (|| -> Result<String, String> {
            let data = std::fs::read(&p).unwrap();
            let mut c = Cluster::parse(&data).map_err(|e| e.to_string())?;
            let same = c.to_bytes().map_err(|e| e.to_string())? == data;
            let x = Fixups::parse(&c).map_err(|e| e.to_string())?;
            let t = Texture::new(&c).map_err(|e| e.to_string())?;
            let i = t.info(&c);
            std::fs::write(p.with_extension("dds"), t.to_dds(&c)).unwrap();
            let big = p.with_file_name(name.replace("small", "big"));
            if name.contains("small") {
                let b = Cluster::load(&big).map_err(|e| e.to_string())?;
                let d = Texture::new(&b).map_err(|e| e.to_string())?.to_dds(&b);
                t.replace_from_dds(&mut c, &d).map_err(|e| e.to_string())?;
                c.save(p.with_extension("theirs")).map_err(|e| e.to_string())?;
            }
            Ok(format!("{same}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}", i.fmt.name(), i.width, i.height, i.levels, x.pointers.len(), x.arrays.len(), c.class_names().join(","), c.asset_paths().join(",")))
        })();
        match said { Ok(s) => println!("{name}\tok\t{s}"), Err(e) => println!("{name}\tno\t{e}") }
    }
}
