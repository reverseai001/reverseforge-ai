// A witness for reverseforge/acl.py: ACL itself (MIT, github.com/nfrechette/acl) packs random movements, and opens blocks that the engine wrote.
//   acl-witness make FOLDER COUNT SEED     N.acl and N.bin (how many bones and pictures, then ten numbers for each bone in each picture, as ACL opens its own block)
//   acl-witness read FOLDER                for each *.acl its *.bin; a block that ACL finds damaged gets none
#include "acl/compression/compress.h"
#include "acl/compression/transform_error_metrics.h"
#include "acl/core/ansi_allocator.h"
#include "acl/decompression/decompress.h"
#include <cmath>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <random>
#include <string>
#include <vector>
namespace fs = std::filesystem;

struct writer final : public acl::track_writer
{
	float* out;
	void RTM_SIMD_CALL write_rotation(uint32_t i, rtm::quatf_arg0 v) { rtm::quat_store(v, out + 10 * i); }
	void RTM_SIMD_CALL write_translation(uint32_t i, rtm::vector4f_arg0 v) { rtm::vector_store3(v, out + 10 * i + 4); }
	void RTM_SIMD_CALL write_scale(uint32_t i, rtm::vector4f_arg0 v) { rtm::vector_store3(v, out + 10 * i + 7); }
};
static bool open(const acl::compressed_tracks& t, const fs::path& to)
{
	if (t.is_valid(true).any()) return false;
	acl::decompression_context<acl::debug_transform_decompression_settings> c;
	if (!c.initialize(t)) return false;
	const uint32_t bones = t.get_num_tracks(), pictures = t.get_num_samples_per_track();
	std::vector<float> all(size_t(10) * bones * pictures);
	// Where pictures were left out, the nearest one is a neighbour. A game asks for what lies between them, and so does this.
	uint32_t flags; std::memcpy(&flags, reinterpret_cast<const char*>(&t) + 28, 4);
	const auto round = flags >> 10 & 1 ? acl::sample_rounding_policy::none : acl::sample_rounding_policy::nearest;
	writer w;
	for (uint32_t i = 0; i < pictures; ++i)
	{
		c.seek(float(i) / t.get_sample_rate(), round);
		w.out = all.data() + size_t(10) * bones * i;
		c.decompress_tracks(w);
	}
	std::ofstream f(to, std::ios::binary);
	f.write(reinterpret_cast<const char*>(&bones), 4); f.write(reinterpret_cast<const char*>(&pictures), 4);
	f.write(reinterpret_cast<const char*>(all.data()), std::streamsize(all.size() * 4));
	return bool(f);
}
int main(int n, char** a)
{
	if (n < 3) return 2;
	const fs::path dir = a[2];
	if (std::string(a[1]) == "read")
	{
		int bad = 0;
		for (const auto& e : fs::directory_iterator(dir))
		{
			if (e.path().extension() != ".acl") continue;
			std::ifstream f(e.path(), std::ios::binary);
			std::vector<char> b((std::istreambuf_iterator<char>(f)), {});
			std::vector<rtm::vector4f> room(b.size() / 16 + 2);	// ACL asks for blocks that begin at a multiple of 16
			std::memcpy(room.data(), b.data(), b.size());
			acl::error_result r;
			const acl::compressed_tracks* t = acl::make_compressed_tracks(room.data(), &r);
			fs::path to = e.path(); to.replace_extension(".bin");
			if (t == nullptr || !open(*t, to)) { ++bad; std::cerr << e.path().filename() << ": " << r.c_str() << "\n"; }
		}
		return bad ? 1 : 0;
	}
	std::mt19937 g(std::stoul(a[4]));
	auto u = [&](float lo, float hi) { return std::uniform_real_distribution<float>(lo, hi)(g); };
	auto pick = [&](int k) { return int(g() % uint32_t(k)); };
	acl::ansi_allocator room;
	acl::qvvf_transform_error_metric metric;
	for (int c = 0; c < std::stoi(a[3]); ++c)
	{
		const uint32_t bones = 1 + pick(c % 3 ? 70 : 6), pictures = 1 + pick(c % 4 ? 180 : 12);
		const float rate = c % 2 ? 30.0F : 60.0F;
		const bool sizes = pick(2) != 0;
		acl::track_array_qvvf list(room, bones);
		for (uint32_t i = 0; i < bones; ++i)
		{
			acl::track_desc_transformf d;
			d.output_index = i; d.parent_index = i == 0 || pick(8) == 0 ? acl::k_invalid_track_index : uint32_t(pick(int(i))); d.precision = 0.01F; d.shell_distance = 3.0F;
			acl::track_qvvf t = acl::track_qvvf::make_reserve(d, room, pictures, rate);
			const int ways = c % 9 == 4 ? 3 : 5;	// those of c % 9 == 4 end where they began
			int how[3] = { pick(ways), pick(ways), sizes ? pick(ways) : 0 };	// at rest, still, smooth, smooth and then still, wild
			float p[3][4][3];
			for (auto& x : p) for (auto& y : x) { y[0] = u(-1, 1); y[1] = u(0.02F, 0.25F); y[2] = u(0, 6); }
			for (uint32_t s = 0; s < pictures; ++s)
			{
				auto at = [&](int k, int j) {
					const float w = how[k] == 1 ? 0.0F : float(how[k] == 3 ? std::min(s, pictures / 3) : c % 9 == 4 && s + 1 == pictures ? 0 : s);
					return how[k] == 4 ? u(-1, 1) : p[k][j][0] * std::sin(p[k][j][1] * w + p[k][j][2]);
				};
				rtm::quatf q = how[0] == 0 ? rtm::quatf(rtm::quat_identity()) : rtm::quat_normalize(rtm::quat_set(at(0, 0), at(0, 1), at(0, 2), at(0, 3) + 0.3F));
				rtm::vector4f m = how[1] == 0 ? rtm::vector_zero() : rtm::vector_set(20 * at(1, 0), 20 * at(1, 1), 20 * at(1, 2));
				rtm::vector4f z = how[2] == 0 ? rtm::vector_set(1.0F) : rtm::vector_set(1 + 0.3F * at(2, 0), 1 + 0.3F * at(2, 1), 1 + 0.3F * at(2, 2));
				t[s] = rtm::qvv_set(q, m, z);
			}
			list[i] = std::move(t);
		}
		acl::compression_settings set = acl::get_default_compression_settings();
		set.error_metric = &metric;
		if (c % 5 == 3) { set.rotation_format = c % 2 ? acl::rotation_format8::quatf_full : acl::rotation_format8::quatf_drop_w_full; }
		if (c % 7 == 4) { set.translation_format = acl::vector_format8::vector3f_full; }
		if (c % 7 == 5) { set.scale_format = acl::vector_format8::vector3f_full; }
		if (c % 6 == 2) { set.metadata.include_track_list_name = set.metadata.include_track_names = set.metadata.include_parent_track_indices = set.metadata.include_track_descriptions = true; }
#if WITH_LOOPS
		set.optimize_loops = c % 3 == 1;
#endif
		acl::compressed_tracks* out = nullptr;
		acl::output_stats stats;
		const acl::error_result r = acl::compress_track_list(room, list, set, out, stats);
		if (r.any()) { std::cerr << c << ": " << r.c_str() << "\n"; return 1; }
		std::ofstream(dir / (std::to_string(c) + ".acl"), std::ios::binary).write(reinterpret_cast<const char*>(out), out->get_size());
		if (!open(*out, dir / (std::to_string(c) + ".bin"))) return 1;
		room.deallocate(out, out->get_size());
	}
	return 0;
}
