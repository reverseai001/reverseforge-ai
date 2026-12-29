// Deterministic use of pugixml: parse, XPath, change and save.
#include <cstdio>
#include <sstream>
#include "pugixml.hpp"
int main(){
    pugi::xml_document d;pugi::xml_parse_result r=d.load_string("<mods><mod id='a' size='3'>one</mod><mod id='b' size='5'>two</mod><!-- note --></mods>");
    std::printf("%d %s\n",(int)r.status,r.description());
    double sum=0;for(pugi::xpath_node n:d.select_nodes("/mods/mod[@size>2]"))sum+=n.node().attribute("size").as_double();
    std::printf("%g %s\n",sum,d.select_node("//mod[@id='b']").node().child_value());
    d.child("mods").append_child("mod").append_attribute("id")="c";d.child("mods").remove_child("none");
    std::ostringstream o;d.save(o,"  ");std::printf("%s",o.str().c_str());
    std::printf("%d\n",(int)d.load_string("<a><b></a>").status);return 0;}
