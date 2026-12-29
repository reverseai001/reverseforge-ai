// @category Pilot
import ghidra.app.script.GhidraScript;
import ghidra.features.bsim.query.*;
import ghidra.features.bsim.query.client.Configuration;
import ghidra.features.bsim.query.description.*;
import ghidra.program.model.listing.*;
import generic.lsh.vector.*;
import com.google.security.binexport.*;
import java.io.*;import java.nio.file.*;import java.util.*;
public class PilotSign extends GhidraScript {
  protected void run() throws Exception {
    String[] a=getScriptArgs(); long t=System.nanoTime();
    LSHVectorFactory vf=FunctionDatabase.generateLSHVectorFactory(); GenSignatures g=new GenSignatures(false);
    Configuration c=FunctionDatabase.loadConfigurationTemplate("medium_nosize"); vf.set(c.weightfactory,c.idflookup,c.info.settings); g.setVectorFactory(vf);
    g.openProgram(currentProgram,null,null,null,"ghidra://localhost/x","/x"); FunctionManager fm=currentProgram.getFunctionManager(); g.scanFunctions(fm.getFunctions(true),fm.getFunctionCount(),monitor);
    try(BufferedWriter w=Files.newBufferedWriter(Path.of(a[0]))){
      Iterator<FunctionDescription> it=g.getDescriptionManager().listAllFunctions();
      while(it.hasNext()){FunctionDescription d=it.next(); if(d.getSignatureRecord()==null)continue; LSHVector v=d.getSignatureRecord().getLSHVector(); StringBuilder b=new StringBuilder("{\"address\":"+d.getAddress()+",\"self\":"+vf.getSelfSignificance(v)+",\"length\":"+v.getLength()+",\"v\":[");
        int n=0; for(HashEntry h:v.getEntries())b.append(n++>0?",":"").append("["+(h.getHash()&0xffffffffL)+","+h.getTF()+","+h.getCoeff()+"]"); w.write(b+"]}\n");}
    } g.dispose(); println("PILOT bsim seconds "+(System.nanoTime()-t)/1e9); t=System.nanoTime();
    BinExport2Builder b=new BinExport2Builder(currentProgram,currentProgram.getMemory()); try(FileOutputStream o=new FileOutputStream(a[1])){b.build(monitor).writeTo(o);} println("PILOT binexport seconds "+(System.nanoTime()-t)/1e9);
  }
}
