// A second pair of eyes for scripts/pilot-models.py: what Nifly (GPL-3.0, https://github.com/ousnius/nifly) sees in a .nif, as JSON.
// It is built and run only on the machine of a test. No code of Nifly is in this repository, and the engine does not use it.
#include "NifFile.hpp"
#include <cstdio>
int main(int count, char** words) {
	nifly::NifFile file;
	if (count != 2 || file.Load(std::filesystem::path(words[1])) != 0) return 1;
	std::printf("{\"unknown\":%s,\"shapes\":[", file.HasUnknown() ? "true" : "false");
	bool first = true;
	for (auto* shape : file.GetShapes()) {
		std::vector<nifly::Vector3> at;
		file.GetVertsForShape(shape, at);
		std::printf("%s{\"name\":\"", first ? "" : ",");
		first = false;
		for (unsigned char c : shape->name.get()) c < 32 || c == '"' || c == '\\' ? std::printf("\\u%04x", c) : std::printf("%c", c);
		std::printf("\",\"vertices\":%u,\"faces\":%u,\"at\":[", unsigned(shape->GetNumVertices()), unsigned(shape->GetNumTriangles()));
		for (size_t i = 0; i < at.size(); i++) std::printf("%s[%.9g,%.9g,%.9g]", i ? "," : "", at[i].x, at[i].y, at[i].z);
		std::printf("]}");
	}
	std::printf("]}\n");
}
