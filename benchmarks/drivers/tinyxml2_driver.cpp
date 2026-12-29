// Original cases for the benchmark.
#include <cstdio>
#include <cstring>
#include "tinyxml2.h"
using namespace tinyxml2;
struct Names : XMLVisitor { int depth = 0; bool VisitEnter(const XMLElement& e, const XMLAttribute* a) override { printf("%*s%s", depth++, "", e.Name()); for (; a; a = a->Next()) printf(" %s=%s", a->Name(), a->Value()); puts(""); return true; } bool VisitExit(const XMLElement&) override { depth--; return true; } bool Visit(const XMLText& t) override { printf("%*s[%s]%d\n", depth, "", t.Value(), t.CData()); return true; } bool Visit(const XMLComment& c) override { printf("%*s!%s\n", depth, "", c.Value()); return true; } };
int main() {
  const char* texts[] = {"<?xml version=\"1.0\"?><a x='1' y=\"&lt;&#x20AC;&#65;\"><!-- c --><b>t &amp; u</b><![CDATA[ <raw> ]]><c/></a>", "<a><b></a>", "<a", "", "<a x=1/>", "<a x='1' x='2'/>", "text", "<a>&unknown;</a>", "<!DOCTYPE d><a/>"};
  for (const char* t : texts) { XMLDocument d; d.Parse(t); printf("%s | %s\n", d.ErrorName(), d.Error() ? d.ErrorStr() : ""); if (!d.Error()) { Names n; d.Accept(&n); XMLPrinter p(0, true); d.Print(&p); puts(p.CStr()); } }
  XMLDocument d; d.InsertEndChild(d.NewDeclaration()); XMLElement* r = d.NewElement("root"); d.InsertEndChild(r); r->SetAttribute("i", -5); r->SetAttribute("b", true); r->SetAttribute("d", 0.25); r->SetAttribute("u", 7u); r->SetAttribute("l", (int64_t)1 << 40);
  XMLElement* k = r->InsertNewChildElement("k"); k->SetText("a<b"); r->InsertFirstChild(d.NewComment("first")); r->InsertAfterChild(k, d.NewElement("k2")); r->LastChildElement()->SetText(3.5); XMLPrinter p; d.Print(&p); puts(p.CStr());
  int i = 0; bool b = false; double f = 0; int64_t l = 0; int q[6]; q[0] = r->QueryIntAttribute("i", &i); q[1] = r->QueryBoolAttribute("b", &b); q[2] = r->QueryDoubleAttribute("d", &f); q[3] = r->QueryInt64Attribute("l", &l); q[4] = r->QueryIntAttribute("none", &i); q[5] = r->QueryIntText(&i); printf("%d %d %d %d %d %d %g %lld\n", q[0], q[1], q[2], q[3], q[4], q[5], f, (long long)l); printf("%d %d %s %d\n", i, b, r->FirstChildElement("k")->GetText(), r->ChildElementCount());
  XMLDocument copy; d.DeepCopy(&copy); r->DeleteAttribute("i"); r->DeleteChild(k); printf("%d %d\n", copy.RootElement()->IntAttribute("i"), r->IntAttribute("i", 99)); XMLHandle h(copy); printf("%s\n", h.FirstChildElement("root").FirstChildElement("k2").ToElement()->GetText()); printf("%s\n", copy.LoadFile("/nonexistent/file.xml") == XML_ERROR_FILE_NOT_FOUND ? copy.ErrorName() : "?");
}
