#include "game.hpp"
namespace rf {
Entity::~Entity() {} int Entity::tick(int n) const { return n; } int Entity::tick(float) { return 0; } int Entity::count;
int Player::tick(int n) const { return n + id; }
void Simd::go() {} void Left::l() {} void Right::r() {} void Both::r() {}
Player player; Mixed mixed; Value value; Bits bits; Tight tight; Four four; Wide wide; HoldsWide holds; Simd simd; Both both; Virtual virt; Pointers pointers{nullptr, {}, {}, nullptr, nullptr, nullptr}; UsesPlain plain; Uses uses; Wrap<Vec> wrap;
}
extern "C" __declspec(dllexport) int rf_add(int a, int b) { return a + b + rf::Entity::count; }
extern "C" { void _purecall() {} int _fltused; }
void operator delete(void*, decltype(sizeof 0)) noexcept {}
