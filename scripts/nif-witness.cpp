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
		std::printf("],\"bones\":{");
		std::vector<std::string> bones;
		file.GetShapeBoneList(shape, bones);
		for (uint32_t i = 0; i < bones.size(); i++) {
			std::unordered_map<uint16_t, float> held;
			file.GetShapeBoneWeights(shape, i, held);
			std::printf("%s\"%u %s\":[", i ? "," : "", unsigned(i), bones[i].c_str());
			bool one = true;
			for (auto& pair : held) std::printf("%s[%u,%.9g]", one ? "" : ",", unsigned(pair.first), pair.second), one = false;
			std::printf("]");
		}
		nifly::NiVector<nifly::BSDismemberSkinInstance::PartitionInfo> body;
		std::vector<int> faces;
		file.GetShapePartitions(shape, body, faces);
		if (faces.empty()) {
			nifly::NifSegmentationInfo segments;
			nifly::NifFile::GetShapeSegments(shape, segments, faces);
		}
		std::printf("},\"body\":[");
		for (uint32_t i = 0; i < body.size(); i++) std::printf("%s%u", i ? "," : "", unsigned(body[i].partID));
		std::printf("],\"face_parts\":[");
		for (size_t i = 0; i < faces.size(); i++) std::printf("%s%d", i ? "," : "", faces[i]);
		std::printf("]}");
	}
	std::printf("],\"moves\":[");
	first = true;
	auto& header = file.GetHeader();
	for (uint32_t i = 0; i < header.GetNumBlocks(); i++) {
		auto* data = header.GetBlock<nifly::NiTransformData>(i);
		if (!data) continue;
		std::printf("%s{\"part\":%u,\"turn\":[", first ? "" : ",", unsigned(i));
		first = false;
		for (size_t k = 0; k < data->quaternionKeys.size(); k++) {
			auto& key = data->quaternionKeys[k];
			std::printf("%s[%.9g,%.9g,%.9g,%.9g,%.9g]", k ? "," : "", key.time, key.value.x, key.value.y, key.value.z, key.value.w);
		}
		std::printf("],\"angles\":[%u,%u,%u],\"at\":[", unsigned(data->xRotations.GetNumKeys()), unsigned(data->yRotations.GetNumKeys()), unsigned(data->zRotations.GetNumKeys()));
		for (uint32_t k = 0; k < data->translations.GetNumKeys(); k++) {
			auto key = data->translations.GetKey(int(k));
			std::printf("%s[%.9g,%.9g,%.9g,%.9g]", k ? "," : "", key.time, key.value.x, key.value.y, key.value.z);
		}
		std::printf("],\"scale\":[");
		for (uint32_t k = 0; k < data->scales.GetNumKeys(); k++) std::printf("%s[%.9g,%.9g]", k ? "," : "", data->scales.GetKey(int(k)).time, data->scales.GetKey(int(k)).value);
		std::printf("]}");
	}
	std::printf("]}\n");
}
